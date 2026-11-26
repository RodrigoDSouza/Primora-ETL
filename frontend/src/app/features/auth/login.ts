
import { ChangeDetectorRef, Component, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { PendingUploadService } from '../../core/services/pending-upload.service';

@Component({
  selector: 'app-login',
  imports: [FormsModule, RouterLink],
  templateUrl: './login.html',
})
export class Login {
  private readonly authService = inject(AuthService);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly changeDetector = inject(ChangeDetectorRef);
  private readonly pendingUpload = inject(PendingUploadService);

  username = '';
  password = '';
  feedback = '';
  isSubmitting = false;

  get hasPendingUpload(): boolean {
    return this.pendingUpload.hasPendingUpload();
  }

  onSubmit(): void {
    if (this.isSubmitting) {
      return;
    }

    this.feedback = '';
    this.isSubmitting = true;

    this.authService.login(this.username.trim(), this.password).subscribe({
      next: () => {
        this.isSubmitting = false;
        this.changeDetector.markForCheck();
        void this.router.navigateByUrl(this.getSafeReturnUrl());
      },
      error: (error: unknown) => {
        this.isSubmitting = false;
        this.feedback =
          error instanceof Error
            ? error.message
            : 'Ocorreu um erro durante o login.';
        this.changeDetector.markForCheck();
      },
    });
  }

  cancelPendingUpload(): void {
    if (!this.pendingUpload.cancel()) {
      this.feedback = 'O envio já está em andamento e não pode ser cancelado agora.';
      this.changeDetector.markForCheck();
      return;
    }
    void this.router.navigateByUrl('/importacoes/nova');
  }

  private getSafeReturnUrl(): string {
    const candidate = this.route.snapshot.queryParamMap.get('returnUrl');
    if (
      !candidate ||
      !candidate.startsWith('/') ||
      candidate.startsWith('//') ||
      candidate.includes('\\') ||
      /[\u0000-\u001f]/.test(candidate)
    ) {
      return '/importacoes/nova';
    }

    try {
      const parsed = this.router.parseUrl(candidate);
      return this.router.serializeUrl(parsed);
    } catch {
      return '/importacoes/nova';
    }
  }
}
