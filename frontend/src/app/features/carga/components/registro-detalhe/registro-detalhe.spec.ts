import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting, HttpTestingController } from '@angular/common/http/testing';
import { of } from 'rxjs';

import { CargaService } from '../../services/carga.service';
import { RegistroDetalhe } from './registro-detalhe';
import { CargaRecordDetail } from '../../models/carga.models';

const detail: CargaRecordDetail = {
  id: 1,
  cliente_id: 42,
  execucao_id: 'execution-id',
  numero_linha: 3,
  dados_originais: { razao_social: 'Nome original', cnpj: '123' },
  valores_tratados: { razao_social: 'Nome tratado', cnpj: '123' },
  valores_efetivos: { razao_social: 'Nome efetivo', cnpj: '123' },
  situacao: 'pendente',
  revisao_direta_id: null,
  avaliacao_direta_id: null,
  ocorrencias: [{
    campo: 'cnpj',
    codigo: 'CNPJ_INVALIDO',
    severidade: 'erro',
    mensagem: 'CNPJ inválido.',
    bloqueante: true,
    origem: 'tratamento',
  }],
  historico: [],
  ultima_avaliacao: null,
};

describe('RegistroDetalhe', () => {
  it('loads the record detail and exposes snapshots and occurrences', () => {
    const cargaService = { getRecordDetail: vi.fn().mockReturnValue(of(detail)) };
    TestBed.configureTestingModule({
      imports: [RegistroDetalhe],
      providers: [{ provide: CargaService, useValue: cargaService }],
    });

    const fixture = TestBed.createComponent(RegistroDetalhe);
    fixture.componentRef.setInput('executionId', 'execution-id');
    fixture.componentRef.setInput('record', { cliente_id: 42 } as never);
    fixture.detectChanges();

    expect(cargaService.getRecordDetail).toHaveBeenCalledWith('execution-id', 42);
    expect(fixture.componentInstance.originalFields).toContainEqual({
      campo: 'razao_social',
      valor: 'Nome original',
    });
    expect(fixture.componentInstance.effectiveFields).toContainEqual({
      campo: 'razao_social',
      valor: 'Nome efetivo',
    });
    expect(fixture.componentInstance.detail?.ocorrencias[0].mensagem).toBe('CNPJ inválido.');
  });
});
