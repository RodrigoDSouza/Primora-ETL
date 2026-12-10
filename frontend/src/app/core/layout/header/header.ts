import { ChangeDetectorRef, Component, inject } from '@angular/core';
import { AsyncPipe } from '@angular/common';
import { Router, RouterLink, RouterLinkActive } from '@angular/router';
import { AuthService } from '../../services/auth.service';

@Component({
  imports: [AsyncPipe, RouterLink, RouterLinkActive],
  selector: 'app-header',
  styleUrl: './header.scss',
  templateUrl: './header.html',
})
export class Header {
  private readonly authService = inject(AuthService);
  private readonly router = inject(Router);
  private readonly changeDetector = inject(ChangeDetectorRef);

  readonly sessionState$ = this.authService.sessionState$;
  readonly currentUser$ = this.authService.currentUser$;
  readonly sessionError$ = this.authService.sessionError$;
  isLoggingOut = false;
  isRetryingSession = false;
  feedback = '';

  logout(): void {
    if (this.isLoggingOut) return;
    this.feedback = '';
    this.isLoggingOut = true;

    this.authService.logout().subscribe({
      next: () => {
        this.isLoggingOut = false;
        this.changeDetector.markForCheck();
        void this.router.navigateByUrl('/');
      },
      error: (error: unknown) => {
        this.isLoggingOut = false;
        this.feedback = error instanceof Error
          ? error.message
          : 'Não foi possível encerrar a sessão.';
        this.changeDetector.markForCheck();
      },
    });
  }

  retrySession(): void {
    if (this.isRetryingSession) return;
    this.isRetryingSession = true;
    this.authService.refreshSession().subscribe({
      next: () => {
        this.isRetryingSession = false;
        this.changeDetector.markForCheck();
      },
      error: () => {
        this.isRetryingSession = false;
        this.changeDetector.markForCheck();
      },
    });
  }
}
