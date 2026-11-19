
import { Component, inject } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';

@Component({
  selector: 'app-login',
  imports: [FormsModule, RouterLink],
  templateUrl: './login.html',
})
export class Login {
  private readonly authService = inject(AuthService);
  private readonly router = inject(Router);

  username = '';
  password = '';
  feedback = '';
  isSubmitting = false;

  onSubmit(): void {
    if (this.isSubmitting) {
      return;
    }

    this.feedback = '';
    this.isSubmitting = true;

    this.authService.login(this.username.trim(), this.password).subscribe({
      next: () => {
        this.isSubmitting = false;
        void this.router.navigateByUrl('/importacoes/nova');
      },
      error: (error: unknown) => {
        this.isSubmitting = false;
        this.feedback =
          error instanceof Error
            ? error.message
            : 'Ocorreu um erro durante o login.';
      },
    });
  }
}
