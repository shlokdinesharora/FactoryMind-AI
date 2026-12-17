import { Injectable } from '@angular/core';

export interface DocumentItem {
  id: string;
  name: string;
  pages: number | null;
  added_at: string | null;
  status: 'processing' | 'ready' | 'failed';
  stage?: 'queued' | 'reading' | 'chunking' | 'embedding' | 'saving' | 'waiting_ollama' | null;
  error?: string | null;
  warning?: string | null;
  warning_needs_review?: boolean;
  pending?: boolean;
  slowUpload?: boolean;
}

export interface DocumentsResponse {
  documents: DocumentItem[];
}

export interface RecycledDocument {
  id: string;
  name: string;
  pages: number | null;
  added_at: string | null;
  deleted_at: string;
}

export type ModelStatus = 'loading' | 'ready' | 'error' | 'offline';

export interface Citation {
  source: string;
  passage: string;
}

export interface EvaluationSummary {
  answer_correctness?: number;
  hit_rate_at_5?: number;
  citation_accuracy?: number;
  unknown_refusals?: number;
  unknown_total?: number;
  average_response_time?: number;
}

export interface StatsResponse {
  document_count: number;
  chunk_count: number;
  questions_asked: number;
  average_response_time: number | null;
  evaluation: EvaluationSummary | null;
  configuration: {
    generation_model: string;
    embedding_model: string;
    retrieval: string;
    inference: string;
    keep_alive: string;
  };
}

export interface ChatTurn {
  id: number;
  question: string;
  answer: string;
  sources: Citation[];
  response_time_seconds: number;
  created_at: string;
}

export interface ChatHistoryResponse {
  session_id: string;
  history: ChatTurn[];
}

export interface AnswerResponse {
  response_time_seconds?: number;
  answer: string;
  source: string | null;
  passage: string | null;
  citations?: Citation[];
}

@Injectable({ providedIn: 'root' })
export class KnowledgeBaseService {
  private readonly api = 'http://127.0.0.1:8000';

  private async request<T>(path: string, options?: RequestInit): Promise<T> {
    const controller = new AbortController();
    const timeoutMs = path === '/api/chat' ? 315000 : options?.method === 'POST' && path === '/api/documents/upload' ? 60000 : 15000;
    const timeout = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await fetch(`${this.api}${path}`, { ...options, signal: controller.signal });
      const data = await response.json().catch(() => ({})) as T & { detail?: string };
      if (!response.ok) throw new Error(data.detail || 'Something went wrong. Please try again.');
      return data;
    } catch (error) {
      if (controller.signal.aborted) throw new Error('The request timed out. Check the backend and try again.');
      throw error;
    } finally { clearTimeout(timeout); }
  }

  stats(): Promise<StatsResponse> {
    return this.request('/api/stats');
  }

  documents(): Promise<DocumentsResponse> {
    return this.request('/api/documents');
  }

  health(): Promise<{ embedding_model: ModelStatus }> {
    return this.request('/api/health');
  }

  loadModel(): Promise<unknown> {
    return this.request('/api/model/load', { method: 'POST' });
  }

  upload(file: File): Promise<DocumentItem> {
    const form = new FormData();
    form.append('file', file);
    return this.request('/api/documents/upload', { method: 'POST', body: form });
  }

  remove(id: string): Promise<unknown> {
    return this.request(`/api/documents/${encodeURIComponent(id)}`, { method: 'DELETE' });
  }

  retryDocument(id: string): Promise<unknown> {
    return this.request(`/api/documents/${encodeURIComponent(id)}/retry`, { method: 'POST' });
  }

  acknowledgeWarning(id: string): Promise<unknown> {
    return this.request(`/api/documents/${encodeURIComponent(id)}/acknowledge-warning`, { method: 'POST' });
  }

  recycleBin(): Promise<{ documents: RecycledDocument[] }> {
    return this.request('/api/recycle-bin');
  }

  restore(id: string): Promise<unknown> {
    return this.request(`/api/recycle-bin/${encodeURIComponent(id)}/restore`, { method: 'POST' });
  }

  deletePermanently(id: string): Promise<unknown> {
    return this.request(`/api/recycle-bin/${encodeURIComponent(id)}`, { method: 'DELETE' });
  }

  ask(question: string, sessionId: string): Promise<AnswerResponse> {
    return this.request('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question,
        session_id: sessionId
      }),
    });
  }

  chatHistory(sessionId: string): Promise<ChatHistoryResponse> {
    return this.request(
      `/api/chat/history/${encodeURIComponent(sessionId)}`
    );
  }

  deleteChatHistory(sessionId: string): Promise<unknown> {
    return this.request(
      `/api/chat/history/${encodeURIComponent(sessionId)}`,
      { method: 'DELETE' }
    );
  }
}
