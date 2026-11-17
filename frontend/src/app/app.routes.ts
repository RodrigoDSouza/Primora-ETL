import { Routes } from '@angular/router';
import { Home } from './features/home/home';
import { Login } from './features/auth/login';
import { Upload } from './features/imports/upload';

export const routes: Routes = [
  {
    path: '',
    component: Home,
  },
  {
    path: 'entrar',
    component: Login,
  },
  {
    path: 'importacoes/nova',
    component: Upload,
  },
  {
    path: '**',
    redirectTo: '',
  },
];
