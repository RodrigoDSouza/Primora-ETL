import { Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { provideRouter, Router, RouterOutlet } from '@angular/router';
import { of } from 'rxjs';
import { AuthService } from '../../core/services/auth.service';
import { Login } from './login';

@Component({ standalone: true, template: '<router-outlet />', imports: [RouterOutlet] })
class LoginTestHost {}

describe('Login returnUrl', () => {
  let router: Router;
  let loginRequest: ReturnType<typeof vi.fn>;
  let fixture: ComponentFixture<LoginTestHost>;

  beforeEach(() => {
    loginRequest = vi.fn(() => of(void 0));
    TestBed.configureTestingModule({
      imports: [LoginTestHost],
      providers: [
        provideRouter([{ path: 'entrar', component: Login }]),
        {
          provide: AuthService,
          useValue: {
            login: loginRequest,
          },
        },
      ],
    });
    router = TestBed.inject(Router);
  });

  async function submitAt(url: string) {
    fixture = TestBed.createComponent(LoginTestHost);
    fixture.detectChanges();
    await router.navigateByUrl(url);
    fixture.detectChanges();
    const navigate = vi.spyOn(router, 'navigateByUrl').mockResolvedValue(true);
    const outlet = fixture.debugElement.query(By.directive(RouterOutlet)).injector.get(RouterOutlet);
    (outlet.component as Login).onSubmit();
    return navigate;
  }

  it('returns to a valid internal URL after a successful login', async () => {
    const navigate = await submitAt('/entrar?returnUrl=%2Fauditoria%3Fpage%3D2');
    expect(navigate).toHaveBeenCalledWith('/auditoria?page=2');
  });

  it('uses the default destination for an external return URL', async () => {
    const navigate = await submitAt('/entrar?returnUrl=https%3A%2F%2Fevil.example');
    expect(navigate).toHaveBeenCalledWith('/importacoes/nova');
  });

  it('rejects protocol-relative return URLs', async () => {
    const navigate = await submitAt('/entrar?returnUrl=%2F%2Fevil.example');
    expect(navigate).toHaveBeenCalledWith('/importacoes/nova');
  });

  it('uses the import page when no return URL was provided', async () => {
    const navigate = await submitAt('/entrar');
    expect(navigate).toHaveBeenCalledWith('/importacoes/nova');
  });
});
