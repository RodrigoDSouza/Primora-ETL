import { Component } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';

@Component({
  selector: 'app-login',
  imports: [FormsModule, RouterLink],
  templateUrl: './login.html',
})
export class Login {
  username = '';
  password = '';
  feedback = '';

  onSubmit(): void {
    this.feedback =
      'A tela está pronta. A autenticação com o Django será conectada depois que concluirmos as telas.';
  }
}
