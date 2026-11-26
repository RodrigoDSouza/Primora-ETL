import { Injectable } from '@angular/core';

export interface PendingUpload {
  file: File;
  delimiter: string;
  sheetName: string;
}

@Injectable({ providedIn: 'root' })
export class PendingUploadService {
  private pending: PendingUpload | null = null;
  private uploadInFlight = false;

  save(upload: PendingUpload): boolean {
    if (this.uploadInFlight || (this.pending && this.pending.file !== upload.file)) {
      return false;
    }
    this.pending = { ...upload };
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

  cancel(): boolean {
    if (this.uploadInFlight) return false;
    this.clear();
    return true;
  }

  clear(): void {
    this.pending = null;
    this.uploadInFlight = false;
  }
}
