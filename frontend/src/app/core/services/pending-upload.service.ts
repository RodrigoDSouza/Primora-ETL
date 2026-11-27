import { Injectable } from '@angular/core';
import type { LocalFilePreview } from './local-file-preview.service';

export interface PendingUpload {
  file: File;
  delimiter: string;
  sheetName: string;
}

@Injectable({ providedIn: 'root' })
export class PendingUploadService {
  private pending: PendingUpload | null = null;
  private selection: PendingUpload | null = null;
  private localPreview: LocalFilePreview | null = null;
  private uploadInFlight = false;

  saveSelection(selection: PendingUpload): void {
    this.selection = { ...selection };
    this.localPreview = null;
  }

  getSelection(): PendingUpload | null {
    return this.selection ? { ...this.selection } : null;
  }

  saveLocalPreview(preview: LocalFilePreview): void {
    this.localPreview = preview;
  }

  getLocalPreview(): LocalFilePreview | null {
    return this.localPreview;
  }

  clearSelection(): void {
    this.selection = null;
    this.localPreview = null;
  }

  save(upload: PendingUpload): boolean {
    if (this.uploadInFlight || (this.pending && this.pending.file !== upload.file)) {
      return false;
    }
    this.pending = { ...upload };
    this.selection = { ...upload };
    return true;
  }

  get(): PendingUpload | null {
    return this.pending ? { ...this.pending } : null;
  }

  hasPendingUpload(): boolean {
    return this.pending !== null;
  }

  beginUpload(): boolean {
    if (this.uploadInFlight) return false;
    this.uploadInFlight = true;
    return true;
  }

  finishUpload(): void {
    this.uploadInFlight = false;
  }

  complete(): void {
    this.pending = null;
    this.uploadInFlight = false;
  }

  cancel(): boolean {
    if (this.uploadInFlight) return false;
    this.clear();
    return true;
  }

  clear(): void {
    this.pending = null;
    this.clearSelection();
    this.uploadInFlight = false;
  }
}
