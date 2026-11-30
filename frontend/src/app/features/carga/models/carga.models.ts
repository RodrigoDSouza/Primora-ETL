export type CargaSituacao = 'todos' | 'pendente' | 'resolvido';

export interface CargaExecution {
  id: string;
  arquivo: {
    id: string;
    nome_original: string;
  };
  tipo: string;
  status: string;
  iniciado_em: string;
  finalizado_em: string | null;
  total_linhas: number;
  versao_regras: string;
}

export interface CargaOccurrence {
  campo: string;
  codigo: string;
  severidade: string;
  mensagem: string;
  bloqueante: boolean;
  origem: string;
}

export interface CargaRecord {
  id: number;
  cliente_id: number;
  execucao_id: string;
  numero_linha: number;
  dados_originais: Record<string, unknown>;
  valores_tratados: Record<string, unknown>;
  valores_efetivos: Record<string, unknown>;
  situacao: Exclude<CargaSituacao, 'todos'>;
  revisao_direta_id: string | null;
  avaliacao_direta_id: string | null;
  ocorrencias: CargaOccurrence[];
}

export interface CargaCounts {
  todos: number;
  pendentes: number;
  resolvidos: number;
}

export interface CargaRecordsPage {
  count: number;
  next: string | null;
  previous: string | null;
  results: CargaRecord[];
  execucao_id: string;
  situacao_selecionada: CargaSituacao;
  contadores: CargaCounts;
}

export interface CargaRevision {
  id: string;
  versao: number;
  usuario_id: number;
  criado_em: string;
  valores_anteriores: Record<string, unknown>;
  valores_efetivos: Record<string, unknown>;
  campos_alterados: string[];
  ocorrencias_validacao: CargaOccurrence[];
  situacao: string;
}

export interface CargaAssessment {
  id: string;
  lote_id: string;
  situacao: string;
  versao_regras: string;
  criado_em: string;
}

export interface CargaRecordDetail extends CargaRecord {
  historico: CargaRevision[];
  ultima_avaliacao: CargaAssessment | null;
}

export interface CargaCorrectionRequest {
  valores: Record<string, unknown>;
}

export interface CargaCorrectionResponse {
  id: string;
  cliente_id: number;
  execucao_id: string;
  versao: number;
  valores_anteriores: Record<string, unknown>;
  valores_efetivos: Record<string, unknown>;
  campos_alterados: string[];
  situacao: string;
  criado_em: string;
}

export interface CargaRevalidationRequest {
  revisao_id: string;
}

export interface CargaRevalidationResponse {
  lote_id: string;
  execucao_id: string;
  total_registros: number;
  pendentes: number;
  resolvidos: number;
  resolvidos_com_alertas: number;
}


export interface CargaGoldSummary {
  sha256_gold: string;
  execucao_id: string;
  arquivo_id: string;
  indicadores: {
    total_registros: number;
    elegiveis: number;
    nao_elegiveis: number;
    registros_com_erros: number;
    registros_com_alertas: number;
    pendencias_abertas: number;
    decisoes_consideradas: number;
    decisoes_aprovadas_aplicadas: number;
    decisoes_rejeitadas: number;
    decisoes_inaplicaveis: number;
  };
}
