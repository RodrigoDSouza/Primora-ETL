import { Routes } from '@angular/router';
import { Home } from './features/home/home';
import { Login } from './features/auth/login';
import { ImportDetail } from './features/imports/detail';
import { Upload } from './features/imports/upload';
import { LocalPreview } from './features/imports/local-preview';
import { Processing } from './features/processing/processing';
import { AuditHistory } from './features/audit/history';
import { Review } from './features/review/review';
import { ReviewHub } from './features/review/review-hub';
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
    path: 'importacoes/previa',
    component: LocalPreview,
  },
  {
    path: 'auditoria',
    component: AuditHistory,
    canActivate: [authGuard],
  },
  {
    path: 'revisao',
    component: ReviewHub,
    canActivate: [authGuard],
  },
  {
    path: 'importacoes/:id/tratamento/execucoes/:executionId/revisao',
    component: Review,
    canActivate: [authGuard],
  },
  {
    path: 'importacoes/:id/tratamento/execucoes/:executionId',
    component: Processing,
    canActivate: [authGuard],
  },
  {
    path: 'importacoes/:id/tratamento',
    component: Processing,
    canActivate: [authGuard],
  },
  {
    path: 'importacoes/:id',
    component: ImportDetail,
    canActivate: [authGuard],
  },
  {
    path: '**',
    redirectTo: '',
  },
];
