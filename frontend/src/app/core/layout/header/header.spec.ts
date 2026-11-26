import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideRouter, Router } from '@angular/router';
import { BehaviorSubject, of } from 'rxjs';
import { AuthService, AuthenticatedUser, SessionState } from '../../services/auth.service';
import { Header } from './header';
import { routes } from '../../../app.routes';

describe('Header', () => {
  let component: Header;
  let fixture: ComponentFixture<Header>;
  let state: BehaviorSubject<SessionState>;
  let user: BehaviorSubject<AuthenticatedUser | null>;
  let logout: ReturnType<typeof vi.fn>;
  let navigateByUrl: ReturnType<typeof vi.fn>;

  beforeEach(async () => {
    state = new BehaviorSubject<SessionState>('anonymous');
    user = new BehaviorSubject<AuthenticatedUser | null>(null);
    logout = vi.fn(() => of(void 0));
    await TestBed.configureTestingModule({
      imports: [Header],
      providers: [
        provideRouter(routes),
        provideHttpClient(),
        { provide: AuthService, useValue: { sessionState$: state, currentUser$: user, logout } },
      ],
    }).compileComponents();

    fixture = TestBed.createComponent(Header);
    component = fixture.componentInstance;
    navigateByUrl = vi.spyOn(TestBed.inject(Router), 'navigateByUrl').mockResolvedValue(true);
    fixture.detectChanges();
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('shows sign in for an anonymous session', () => {
    expect(fixture.nativeElement.textContent).toContain('Entrar');
    expect(fixture.nativeElement.querySelector('button')).toBeNull();
  });

  it('does not show an anonymous action while the session is loading', () => {
    state.next('loading');
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Verificando sessão');
    expect(fixture.nativeElement.querySelector('a.button')).toBeNull();
  });

  it('shows the display name and logs out an authenticated user', async () => {
    user.next({ id: 8, nome_exibicao: 'Analista Primora', permissoes: [] });
    state.next('authenticated');
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain('Analista Primora');
    expect(fixture.nativeElement.textContent).toContain('Sair');
    fixture.nativeElement.querySelector('button').click();
    await fixture.whenStable();

    expect(logout).toHaveBeenCalledOnce();
    expect(navigateByUrl).toHaveBeenCalledWith('/');
  });
});
