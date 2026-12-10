import { Routes } from '@angular/router';
import { Home } from './features/home/home';
import { Login } from './features/auth/login';
import { ImportDetail } from './features/imports/detail';
import { Upload } from './features/imports/upload';
import { Carga } from './features/carga/carga';
import { AuditHistory } from './features/audit/history';
import { authGuard } from './core/guards/auth.guard';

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
    path: 'auditoria',
    component: AuditHistory,
    canActivate: [authGuard],
  },
  {
    path: 'revisao',
    redirectTo: 'auditoria',
    pathMatch: 'full',
  },
  {
    path: 'importacoes/:id/tratamento/execucoes/:executionId/revisao',
    redirectTo: '/importacoes/:id/tratamento/execucoes/:executionId',
    pathMatch: 'full',
  },
  {
    path: 'importacoes/:id/tratamento/execucoes/:executionId',
    component: Carga,
    canActivate: [authGuard],
  },
  {
    path: 'importacoes/:id/tratamento',
    component: Carga,
    canActivate: [authGuard],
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
