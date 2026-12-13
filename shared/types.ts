/**
 * Jejak Sitasi - Type Definitions (TypeScript)
 */

export interface TextCoordinates {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface JejakSitasi {
  id: string;
  citeKey?: string;
  title: string;
  authors?: string[];
  year?: number;
  journal?: string;
  doi?: string;
  url?: string;
  pdfPath: string;
  pdfHash?: string;
  page: number;
  quoteText: string;
  contextBefore?: string;
  contextAfter?: string;
  textCoordinates?: TextCoordinates;
  mendeleyId?: string;
  notes?: string;
  createdAt?: string;
}

export interface CitationRegistry {
  version: string;
  citations: Record<string, JejakSitasi>;
}

export interface VerificationRequest {
  citationId?: string;
  pdfPath?: string;
  page?: number;
  quoteText?: string;
}

export interface ViewerState {
  currentCitation: JejakSitasi | null;
  currentPage: number;
  totalPages: number;
  zoom: number;
  highlightCount: number;
}
