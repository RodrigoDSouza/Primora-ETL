import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';

import { CargaService } from '../../services/carga.service';
import { RegistroDetalhe } from './registro-detalhe';
import { CargaOccurrence, CargaRecordDetail } from '../../models/carga.models';

const occurrence: CargaOccurrence = {
  campo: 'cnpj',
  codigo: 'CNPJ_INVALIDO',
  severidade: 'erro',
  mensagem: 'CNPJ inválido.',
  bloqueante: true,
  origem: 'tratamento',
};

const alertOccurrence: CargaOccurrence = {
  campo: 'bairro_informado',
  codigo: 'BAIRRO_AUSENTE',
  severidade: 'alerta',
  mensagem: 'Bairro não informado.',
  bloqueante: false,
  origem: 'tratamento',
};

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
  ocorrencias: [occurrence, alertOccurrence],
  historico: [],
  ultima_avaliacao: null,
};

describe('RegistroDetalhe', () => {
  function createComponent() {
    const cargaService = {
      getRecordDetail: vi.fn().mockReturnValue(of(detail)),
      correctRecord: vi.fn().mockReturnValue(of({
        id: 'revision-id',
        cliente_id: 42,
        execucao_id: 'execution-id',
        versao: 1,
        valores_anteriores: {},
        valores_efetivos: {},
        campos_alterados: ['cnpj'],
        situacao: 'aguardando_validacao',
        criado_em: '2026-11-30T10:00:00Z',
      })),
      revalidate: vi.fn().mockReturnValue(of({
        lote_id: 'batch-id',
        execucao_id: 'execution-id',
        total_registros: 1,
        pendentes: 0,
        resolvidos: 1,
        resolvidos_com_alertas: 0,
      })),
    };

    TestBed.configureTestingModule({
      imports: [RegistroDetalhe],
      providers: [{ provide: CargaService, useValue: cargaService }],
    });

    const fixture = TestBed.createComponent(RegistroDetalhe);
    fixture.componentRef.setInput('executionId', 'execution-id');
    fixture.componentRef.setInput('record', { cliente_id: 42 } as never);
    fixture.detectChanges();
    return { fixture, cargaService };
  }

  it('loads the record detail and exposes snapshots and occurrences', () => {
    const { fixture, cargaService } = createComponent();
    const component = fixture.componentInstance;

    expect(cargaService.getRecordDetail).toHaveBeenCalledWith('execution-id', 42);
    expect(component.originalFields).toContainEqual({
      campo: 'razao_social',
      valor: 'Nome original',
    });
    expect(component.effectiveFields).toContainEqual({
      campo: 'razao_social',
      valor: 'Nome efetivo',
    });
    expect(component.pendingOccurrences).toHaveLength(1);
    expect(component.alertOccurrences).toHaveLength(1);
    expect(component.alertOccurrences[0]).toEqual(alertOccurrence);
  });

  it('creates a correction revision and revalidates the batch', () => {
    const { fixture, cargaService } = createComponent();
    const component = fixture.componentInstance;
    const updated = vi.fn();
    component.updated.subscribe(updated);

    component.toggleOccurrence(occurrence);
    component.setDraftValue('cnpj', '12345678000199');
    component.saveOccurrence(occurrence);

    expect(cargaService.correctRecord).toHaveBeenCalledWith('execution-id', 42, {
      valores: { cnpj: '12345678000199' },
    });
    expect(cargaService.revalidate).toHaveBeenCalledWith('execution-id', {
      revisao_id: 'revision-id',
    });
    expect(updated).toHaveBeenCalled();
    expect(component.actionMessage).toContain('Revalidação concluída');
  });

  it('allows expanding and optionally correcting a non-blocking alert', () => {
    const { fixture, cargaService } = createComponent();
    const component = fixture.componentInstance;

    component.toggleOccurrence(alertOccurrence);
    expect(component.isOccurrenceExpanded(alertOccurrence)).toBe(true);
    expect(component.actionLabel(alertOccurrence)).toContain('opcional');
    component.setDraftValue('bairro_informado', 'Centro');
    component.saveOccurrence(alertOccurrence);

    expect(cargaService.correctRecord).toHaveBeenCalledWith('execution-id', 42, {
      valores: { bairro_informado: 'Centro' },
    });
  });

  it('rejects an empty correction before calling the API', () => {
    const { fixture, cargaService } = createComponent();
    const component = fixture.componentInstance;

    component.toggleOccurrence(occurrence);
    component.setDraftValue('cnpj', '   ');
    component.saveOccurrence(occurrence);

    expect(cargaService.correctRecord).not.toHaveBeenCalled();
    expect(component.actionError).toContain('não pode ficar vazio');
  });

  it('does not allow an unchanged effective value to be submitted', () => {
    const { fixture, cargaService } = createComponent();
    const component = fixture.componentInstance;

    component.toggleOccurrence(occurrence);
    component.setDraftValue('cnpj', '123');
    component.saveOccurrence(occurrence);

    expect(cargaService.correctRecord).not.toHaveBeenCalled();
    expect(component.actionError).toContain('diferente');
  });
});
