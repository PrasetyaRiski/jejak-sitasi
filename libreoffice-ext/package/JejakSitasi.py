# -*- coding: utf-8 -*-
"""
Jejak Sitasi - LibreOffice Writer PyUNO Extension Component
Provides floating citation side panel, smart document-order renumbering,
and 100% in-app evidence verification.
"""

from __future__ import annotations

import functools
import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
import uuid
import webbrowser
from pathlib import Path

import uno
import unohelper
from com.sun.star.awt import (
    XActionListener,
    XItemListener,
    XTopWindowListener,
)
from com.sun.star.frame import XDispatch, XDispatchProvider
from com.sun.star.task import XJobExecutor

SERVER_URL = "http://127.0.0.1:8989"


# -----------------------------------------------------------------------------
# Formatting Helpers
# -----------------------------------------------------------------------------
def to_superscript(num: int) -> str:
    sup_map = {
        "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴",
        "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹",
    }
    return "".join(sup_map.get(ch, ch) for ch in str(num))


def parse_bookmark_name(name: str) -> tuple[str, str, str]:
    """Parse (cite_id, nonce, fmt) from a bookmark name.

    Supports:
    - jejakcite::<cite_id>::<nonce>::<fmt>  (new format, colon-delimited)
    - jejakcite--<cite_id>--<nonce>--<fmt>  (legacy format, preserves internal dashes)
    - jejak_cite_<cite_id> / anchored_cite_<cite_id> (v1 legacy)
    """
    if name.startswith("jejakcite::"):
        parts = name.split("::")
        if len(parts) >= 4:
            return parts[1], parts[2], parts[3]
    if name.startswith("jejakcite--"):
        parts = name.split("--")
        if len(parts) >= 4:
            fmt = parts[-1]
            nonce = parts[-2]
            cite_id = "--".join(parts[1:-2])
            return cite_id, nonce, fmt
    if name.startswith("jejak_cite_"):
        return name.replace("jejak_cite_", ""), "", "num"
    if name.startswith("anchored_cite_"):
        return name.replace("anchored_cite_", ""), "", "num"
    return "", "", ""


def format_author_year(c: dict) -> str:
    if not c:
        return "(Anonim, t.t.)"
    authors = c.get("authors") or []
    if authors:
        last_name = (authors[0] or "").strip().split()[-1]
        if len(authors) == 1:
            author_str = last_name
        elif len(authors) == 2:
            second = (authors[1] or "").strip().split()[-1]
            author_str = f"{last_name} & {second}"
        else:
            author_str = f"{last_name} et al."
    elif c.get("title"):
        words = (c.get("title") or "").strip().split()[:2]
        author_str = " ".join(words)
    else:
        author_str = "Anonim"
    year_str = str(c.get("year") or "t.t.")
    return f"({author_str}, {year_str})"


def get_list_display_text(c: dict) -> str:
    authors = c.get("authors") or []
    if authors:
        last_name = (authors[0] or "").strip().split()[-1]
        if len(authors) == 1:
            author_str = last_name
        elif len(authors) == 2:
            second = (authors[1] or "").strip().split()[-1]
            author_str = f"{last_name} & {second}"
        else:
            author_str = f"{last_name} et al."
    elif c.get("title"):
        words = (c.get("title") or "").strip().split()[:2]
        author_str = " ".join(words)
    else:
        author_str = "Anonim"

    year_str = str(c.get("year") or "t.t.")
    title_str = (c.get("title") or c.get("citeKey") or c.get("id") or "").strip()
    if len(title_str) > 36:
        title_str = title_str[:34] + "…"

    prefix = "[Bukti] " if (c.get("quoteText") or "").strip() else ""
    return f"{prefix}{author_str} ({year_str}) — {title_str}"


# -----------------------------------------------------------------------------
# Dialog Event Listeners
# -----------------------------------------------------------------------------
class PanelActionListener(unohelper.Base, XActionListener):
    def __init__(self, panel):
        self.panel = panel

    def actionPerformed(self, event):
        cmd = event.ActionCommand
        if cmd == "search":
            self.panel.apply_search()
        elif cmd == "insert":
            self.panel.insert_selected(and_focus=False)
        elif cmd == "insert_focus":
            self.panel.insert_selected(and_focus=True)
        elif cmd == "open_viewer":
            self.panel.focus_selected()
        elif cmd == "renumber":
            self.panel.renumber_doc()
        elif cmd == "refresh":
            self.panel.refresh_citations()

    def disposing(self, event):
        pass


class PanelItemListener(unohelper.Base, XItemListener):
    def __init__(self, panel):
        self.panel = panel

    def itemStateChanged(self, event):
        self.panel.on_selection_changed()

    def disposing(self, event):
        pass


class PanelWindowListener(unohelper.Base, XTopWindowListener):
    def __init__(self, panel):
        self.panel = panel

    def windowOpened(self, event): pass
    def windowClosing(self, event):
        if event.Source:
            event.Source.setVisible(False)
    def windowClosed(self, event): pass
    def windowMinimized(self, event): pass
    def windowNormalized(self, event): pass
    def windowActivated(self, event): pass
    def windowDeactivated(self, event): pass
    def disposing(self, event): pass


class PanelFormatListener(unohelper.Base, XItemListener):
    """Remembers the citation format the user picked last."""

    def __init__(self, panel):
        self.panel = panel

    def itemStateChanged(self, event):
        global _LAST_FORMAT
        try:
            _LAST_FORMAT = int(event.Source.getSelectedItemPos())
        except Exception:
            pass

    def disposing(self, event):
        pass


# -----------------------------------------------------------------------------
# Main UNO Component Job
# -----------------------------------------------------------------------------
_PANEL_INSTANCE = None
_LAST_FORMAT = 0

class JejakSitasiJob(unohelper.Base, XJobExecutor, XDispatchProvider, XDispatch):
    def __init__(self, ctx):
        self.ctx = ctx
        self.smgr = ctx.ServiceManager
        self.dialog = None
        self.citations: list[dict] = []
        self.filtered_citations: list[dict] = []

    # ----------------------------------------------------------------- protocol
    def trigger(self, args):
        cmd = args.strip()
        if "panel" in cmd or "insert" in cmd:
            self.open_panel()
        elif "verify" in cmd:
            self.verify_cursor()
        elif "renumber" in cmd:
            self.renumber_all()
        elif "studio" in cmd:
            self.open_studio()

    def queryDispatch(self, url, target_frame_name, search_flags):
        if url.Complete.startswith("service:org.jejaksitasi.WriterExtension"):
            return self
        return None

    def queryDispatches(self, requests):
        return [self.queryDispatch(r.URL, r.TargetFrameName, r.SearchFlags) for r in requests]

    def dispatch(self, url, args):
        path = url.Complete
        if "panel" in path or "insert" in path:
            self.open_panel()
        elif "verify" in path:
            self.verify_cursor()
        elif "renumber" in path:
            self.renumber_all()
        elif "studio" in path:
            self.open_studio()

    def addStatusListener(self, listener, url): pass
    def removeStatusListener(self, listener, url): pass

    # ----------------------------------------------------------------- document
    def get_desktop(self):
        return self.smgr.createInstanceWithContext("com.sun.star.frame.Desktop", self.ctx)

    def get_current_document(self):
        desktop = self.get_desktop()
        return desktop.getCurrentComponent()

    # ----------------------------------------------------------------- server
    def server_is_up(self) -> bool:
        try:
            with urllib.request.urlopen(f"{SERVER_URL}/api/health", timeout=0.8) as resp:
                return resp.status == 200
        except Exception:
            return False

    def ensure_server(self) -> bool:
        if self.server_is_up():
            return True

        candidates = []
        home = Path.home()
        if os.name == "nt":
            local = os.environ.get("LOCALAPPDATA")
            if local:
                candidates.append(
                    [str(Path(local) / "Programs" / "JejakSitasi" / "jejak-sitasi.exe"), "--server-only"]
                )
        candidates.append([str(home / ".local" / "bin" / "jejak-sitasi"), "--server-only"])

        for command in candidates:
            if not os.path.isfile(command[0]) and command[0] != "jejak-sitasi":
                continue
            try:
                subprocess.Popen(
                    command,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except Exception:
                continue
            for _ in range(30):
                time.sleep(0.1)
                if self.server_is_up():
                    return True
        return self.server_is_up()

    def open_url(self, url: str) -> None:
        self.ensure_server()
        cite_id = ""
        try:
            parsed = urllib.parse.urlparse(url)
            qs = urllib.parse.parse_qs(parsed.query)
            cite_id = qs.get("citeId", [""])[0] or ""
        except Exception:
            pass

        try:
            req_url = f"{SERVER_URL}/api/focus"
            if cite_id:
                req_url += f"?citeId={urllib.parse.quote(cite_id)}"
            req = urllib.request.Request(req_url)
            with urllib.request.urlopen(req, timeout=0.8) as resp:
                if resp.status == 200:
                    payload = json.loads(resp.read().decode("utf-8"))
                    if payload.get("handled_in_app"):
                        return
        except Exception:
            pass

        # Fallback to browser only if desktop app is not running
        webbrowser.open(url)

    def fetch_citations(self, query: str = "") -> list[dict]:
        try:
            url = f"{SERVER_URL}/api/citations"
            if query:
                url += f"?q={urllib.parse.quote(query)}"
            req = urllib.request.Request(url)
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                if resp.status == 200:
                    return json.loads(resp.read().decode("utf-8"))
        except Exception as e:
            print(f"[JejakSitasi] Error fetching citations: {e}")
        return []

    # ----------------------------------------------------------------- dialog UI
    def open_panel(self):
        """Show a single reusable floating panel (one per office process)."""
        global _PANEL_INSTANCE
        self.ensure_server()

        if _PANEL_INSTANCE is not None and _PANEL_INSTANCE is not self:
            try:
                _PANEL_INSTANCE._show_panel()
                return
            except Exception:
                _PANEL_INSTANCE = None

        _PANEL_INSTANCE = self
        self._show_panel()

    def _show_panel(self):
        global _PANEL_INSTANCE
        if self.dialog is not None:
            try:
                self.dialog.setVisible(True)
                self.dialog.toFront()
                self.refresh_citations()
                return
            except Exception:
                self.dialog = None

        try:
            self._create_panel_dialog()
        except Exception:
            if _PANEL_INSTANCE is self:
                _PANEL_INSTANCE = None
            raise
        self.refresh_citations()

    def _create_panel_dialog(self):
        model = self.smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialogModel", self.ctx)
        model.Title = "Jejak Sitasi — Panel Rujukan & Sitasi"
        model.PositionX = 140
        model.PositionY = 80
        model.Width = 264
        model.Height = 334

        def add_ctrl(name, srv, props):
            m = model.createInstance(f"com.sun.star.awt.UnoControl{srv}Model")
            for k, v in props.items():
                setattr(m, k, v)
            model.insertByName(name, m)
            return m

        add_ctrl("lblSearch", "FixedText", {
            "PositionX": 8, "PositionY": 8, "Width": 248, "Height": 12,
            "Label": "Cari rujukan (judul, penulis, tahun):",
        })
        add_ctrl("txtSearch", "Edit", {
            "PositionX": 8, "PositionY": 22, "Width": 198, "Height": 15,
        })
        add_ctrl("btnSearch", "Button", {
            "PositionX": 210, "PositionY": 22, "Width": 46, "Height": 15,
            "Label": "Cari",
            "Tag": "search",
        })
        add_ctrl("lstCitations", "ListBox", {
            "PositionX": 8, "PositionY": 41, "Width": 248, "Height": 92,
            "Dropdown": False,
        })
        add_ctrl("lblDetail", "FixedText", {
            "PositionX": 8, "PositionY": 137, "Width": 248, "Height": 12,
            "Label": "Detail Rujukan Terpilih:",
        })
        add_ctrl("txtDetail", "Edit", {
            "PositionX": 8, "PositionY": 151, "Width": 248, "Height": 70,
            "MultiLine": True, "ReadOnly": True, "VScroll": True,
        })
        add_ctrl("lblFormat", "FixedText", {
            "PositionX": 8, "PositionY": 226, "Width": 72, "Height": 12,
            "Label": "Format Sitasi:",
        })
        add_ctrl("lstFormat", "ListBox", {
            "PositionX": 82, "PositionY": 224, "Width": 174, "Height": 14,
            "Dropdown": True,
            "StringItemList": (
                "[1] Nomor Dokumen (IEEE)",
                "(Penulis, Tahun) (APA)",
                "Superscript ¹ (Nature/AMA)",
            ),
        })
        add_ctrl("btnInsert", "Button", {
            "PositionX": 8, "PositionY": 244, "Width": 120, "Height": 18,
            "Label": "Sisipkan ke Naskah",
            "Tag": "insert",
        })
        add_ctrl("btnInsertFocus", "Button", {
            "PositionX": 134, "PositionY": 244, "Width": 122, "Height": 18,
            "Label": "Sisip & Buka Bukti",
            "Tag": "insert_focus",
        })
        add_ctrl("btnOpenViewer", "Button", {
            "PositionX": 8, "PositionY": 268, "Width": 164, "Height": 16,
            "Label": "Lihat Bukti PDF di Desktop",
            "Tag": "open_viewer",
        })
        add_ctrl("btnRenumber", "Button", {
            "PositionX": 178, "PositionY": 268, "Width": 78, "Height": 16,
            "Label": "Rapikan Urutan",
            "Tag": "renumber",
        })
        add_ctrl("lblStatus", "FixedText", {
            "PositionX": 8, "PositionY": 290, "Width": 248, "Height": 20,
            "Label": "Server aktif.",
            "TextColor": 0x4a4a4a,
        })

        self.dialog = self.smgr.createInstanceWithContext("com.sun.star.awt.UnoControlDialog", self.ctx)
        self.dialog.setModel(model)

        toolkit = self.smgr.createInstanceWithContext("com.sun.star.awt.Toolkit", self.ctx)
        self.dialog.createPeer(toolkit, None)

        # Wire listeners
        action_listener = PanelActionListener(self)
        for name in ("btnSearch", "btnInsert", "btnInsertFocus", "btnOpenViewer", "btnRenumber"):
            ctrl = self.dialog.getControl(name)
            model_tag = model.getByName(name).Tag
            ctrl.setActionCommand(model_tag)
            ctrl.addActionListener(action_listener)

        # ListBox item listener
        lst_ctrl = self.dialog.getControl("lstCitations")
        lst_ctrl.addItemListener(PanelItemListener(self))

        # Restore the last chosen format instead of resetting to IEEE.
        fmt_ctrl = self.dialog.getControl("lstFormat")
        fmt_ctrl.selectItemPos(max(0, min(2, _LAST_FORMAT)), True)
        fmt_ctrl.addItemListener(PanelFormatListener(self))

        # Window closing listener
        self.dialog.addTopWindowListener(PanelWindowListener(self))
        self.dialog.setVisible(True)

    def refresh_citations(self):
        if not self.dialog:
            return
        query = self.dialog.getControl("txtSearch").getText().strip()
        previous = self.get_selected_citation()
        previous_id = (previous or {}).get("id")

        data = self.fetch_citations(query)
        self.citations = data
        self.filtered_citations = data

        lst = self.dialog.getControl("lstCitations")
        lst.removeItems(0, lst.getItemCount())

        items = [get_list_display_text(c) for c in self.filtered_citations]
        if items:
            lst.addItems(tuple(items), 0)
            # Keep the user's current reference selected; only fall back to the
            # first row when nothing was selected before.
            target = 0
            if previous_id:
                for index, c in enumerate(self.filtered_citations):
                    if c.get("id") == previous_id:
                        target = index
                        break
            lst.selectItemPos(target, True)
            self.on_selection_changed()
            self._set_status(f"Server aktif ({len(items)} rujukan dimuat).")
        else:
            self.dialog.getControl("txtDetail").setText("(Tidak ada rujukan yang cocok)")
            self._set_status("Tidak ada rujukan yang cocok.")

    def apply_search(self):
        self.refresh_citations()

    def on_selection_changed(self):
        if not self.dialog:
            return
        lst = self.dialog.getControl("lstCitations")
        pos = lst.getSelectedItemPos()
        if 0 <= pos < len(self.filtered_citations):
            c = self.filtered_citations[pos]
            title = c.get("title") or c.get("citeKey") or c.get("id")
            authors = ", ".join(c.get("authors") or []) or "Penulis belum terdata"
            year = c.get("year") or "t.t."
            journal = c.get("journal") or "-"
            page = c.get("page") or 1
            quote = c.get("quoteText") or "(Belum ada kalimat bukti yang ditandai pada PDF ini)"

            detail = (
                f"Judul: {title}\n"
                f"Penulis: {authors}\n"
                f"Tahun: {year} | Jurnal: {journal} | Hlm: {page}\n\n"
                f"Bukti Teks:\n\"{quote}\""
            )
            self.dialog.getControl("txtDetail").setText(detail)

    def get_selected_citation(self) -> dict | None:
        if not self.dialog:
            return None
        lst = self.dialog.getControl("lstCitations")
        pos = lst.getSelectedItemPos()
        if 0 <= pos < len(self.filtered_citations):
            return self.filtered_citations[pos]
        return None

    def _set_status(self, text: str):
        if self.dialog:
            try:
                self.dialog.getControl("lblStatus").setText(text)
            except Exception:
                pass

    # ----------------------------------------------------------------- actions
    def insert_selected(self, and_focus: bool = False):
        c = self.get_selected_citation()
        if not c:
            self._set_status("Pilih salah satu rujukan terlebih dahulu.")
            return

        doc = self.get_current_document()
        if not doc or not hasattr(doc, "getText"):
            self._set_status("Buka dokumen naskah Writer terlebih dahulu.")
            return

        fmt_pos = 0
        if self.dialog:
            fmt_pos = self.dialog.getControl("lstFormat").getSelectedItemPos()
        global _LAST_FORMAT
        _LAST_FORMAT = max(0, min(2, fmt_pos))

        # Determine initial format
        if fmt_pos == 1:
            fmt_code = "ay"
            display_text = format_author_year(c)
        elif fmt_pos == 2:
            fmt_code = "sup"
            display_text = "¹"
        else:
            fmt_code = "num"
            display_text = "[...]"

        controller = doc.getCurrentController()
        view_cursor = controller.getViewCursor()
        text = view_cursor.getText()

        # Insert placeholder text
        text.insertString(view_cursor, display_text, False)
        view_cursor.goLeft(len(display_text), True)

        # Unique bookmark wrapping the citation
        nonce = uuid.uuid4().hex[:8]
        cite_id = c["id"]
        bm_name = f"jejakcite::{cite_id}::{nonce}::{fmt_code}"
        bm = doc.createInstance("com.sun.star.text.Bookmark")
        bm.setName(bm_name)
        text.insertTextContent(view_cursor, bm, True)

        # Set HyperLink properties on the anchor
        anchor = bm.getAnchor()
        anchor.setPropertyValue("HyperLinkURL", f"{SERVER_URL}/viewer?citeId={urllib.parse.quote(cite_id)}")
        anchor.setPropertyValue("HyperLinkName", f"JejakCite_{cite_id}")
        view_cursor.collapseToEnd()

        # Automatically renumber entire document according to appearance order
        total = self.renumber_all()
        self._set_status(f"Sitasi disisipkan. {total} rujukan di dokumen telah dirapikan.")

        if and_focus:
            self.open_url(f"{SERVER_URL}/viewer?citeId={cite_id}")

    def focus_selected(self):
        c = self.get_selected_citation()
        if c:
            self.open_url(f"{SERVER_URL}/viewer?citeId={c['id']}")

    def renumber_all(self) -> int:
        doc = self.get_current_document()
        if not doc or not hasattr(doc, "getText"):
            return 0

        text = doc.getText()
        bms = doc.getBookmarks()
        jejak_bms = []
        for i in range(bms.getCount()):
            b = bms.getByIndex(i)
            name = b.getName()
            if name.startswith("jejakcite::") or name.startswith("jejakcite--"):
                jejak_bms.append(b)

        if not jejak_bms:
            return 0

        # Sort bookmarks by appearance order in document
        def cmp_bm(b1, b2):
            try:
                return -text.compareRegionStarts(b1.getAnchor(), b2.getAnchor())
            except Exception:
                return 0

        sorted_bms = sorted(jejak_bms, key=functools.cmp_to_key(cmp_bm))

        cite_order = {}
        next_num = 1
        live_by_id = None  # lazily fetched, only when an author-year citation exists

        for b in sorted_bms:
            cite_id, nonce, fmt = parse_bookmark_name(b.getName())
            if not cite_id:
                continue

            # Only numeric formats consume a document number; APA author-year
            # citations must not make the first IEEE citation become [2].
            if fmt in ("num", "sup") and cite_id not in cite_order:
                cite_order[cite_id] = next_num
                next_num += 1
            num = cite_order.get(cite_id, 0)

            try:
                anchor = b.getAnchor()
                if fmt == "num" and num:
                    anchor.setString(f"[{num}]")
                elif fmt == "sup" and num:
                    anchor.setString(to_superscript(num))
                elif fmt == "ay":
                    if live_by_id is None:
                        live_by_id = {c.get("id"): c for c in self.fetch_citations("")}
                    record = live_by_id.get(cite_id)
                    if record:
                        anchor.setString(format_author_year(record))
                anchor.setPropertyValue(
                    "HyperLinkURL",
                    f"{SERVER_URL}/viewer?citeId={urllib.parse.quote(cite_id)}",
                )
                anchor.setPropertyValue("HyperLinkName", f"JejakCite_{cite_id}")
            except Exception:
                pass

        self._set_status(f"Penomoran dirapikan ({len(jejak_bms)} sitasi).")
        return len(jejak_bms)

    def renumber_doc(self):
        count = self.renumber_all()
        self._set_status(f"Berhasil merapikan {count} sitasi di dokumen.")

    def verify_cursor(self):
        doc = self.get_current_document()
        if not doc or not hasattr(doc, "getCurrentController"):
            self.open_url(f"{SERVER_URL}/viewer")
            return

        controller = doc.getCurrentController()
        view_cursor = controller.getViewCursor()

        # 1. Check hyperlink on view cursor
        try:
            hyperlink = view_cursor.getPropertyValue("HyperLinkURL")
            if hyperlink and "viewer" in hyperlink:
                self.open_url(hyperlink)
                return
        except Exception:
            pass

        # 2. Check bookmarks covering the cursor
        try:
            text = doc.getText()
            bms = doc.getBookmarks()
            cursor_start = view_cursor.getStart()

            for i in range(bms.getCount()):
                bm = bms.getByIndex(i)
                name = bm.getName()
                cite_id, nonce, fmt = parse_bookmark_name(name)
                if cite_id:
                    anchor = bm.getAnchor()
                    # Check if cursor is inside or adjacent to bookmark range
                    if text.compareRegionStarts(cursor_start, anchor.getStart()) >= 0 and \
                       text.compareRegionStarts(cursor_start, anchor.getEnd()) <= 0:
                        self.open_url(f"{SERVER_URL}/viewer?citeId={urllib.parse.quote(cite_id)}")
                        return
        except Exception:
            pass

        # 3. Check plain text marker [AnchoredCite:id] near cursor
        try:
            text = doc.getText()
            text_cursor = text.createTextCursorByRange(view_cursor)
            text_cursor.gotoStartOfSentence(False)
            text_cursor.gotoEndOfSentence(True)
            sentence = text_cursor.getString()
            match = re.search(r"\[AnchoredCite:\s*([^\]]+)\]", sentence, re.IGNORECASE)
            if match:
                cite_id = match.group(1).strip()
                self.open_url(f"{SERVER_URL}/viewer?citeId={urllib.parse.quote(cite_id)}")
                return
        except Exception:
            pass

        # If nothing under cursor, open the floating panel so the user can pick/verify
        self.open_panel()

    def open_studio(self):
        self.open_url(f"{SERVER_URL}/viewer")


# -----------------------------------------------------------------------------
# UNO Service Registration
# -----------------------------------------------------------------------------
g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(
    JejakSitasiJob,
    "org.jejaksitasi.WriterExtension",
    ("com.sun.star.task.XJobExecutor", "com.sun.star.frame.XDispatchProvider"),
)
