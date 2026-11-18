import { Routes } from '@angular/router';
import { Home } from './features/home/home';
import { Login } from './features/auth/login';
import { ImportDetail } from './features/imports/detail';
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
    path: 'importacoes/:id',
    component: ImportDetail,
  },
  {
    path: '**',
    redirectTo: '',
  },
];
