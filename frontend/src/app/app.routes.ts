import { Routes } from '@angular/router';
import { Home } from './features/home/home';
import { Login } from './features/auth/login';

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
    path: '**',
    redirectTo: '',
  },
];
