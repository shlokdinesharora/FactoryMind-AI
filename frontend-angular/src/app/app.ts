import { Component, computed, ElementRef, inject, OnDestroy, OnInit, signal, ViewChild } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Citation, DocumentItem, KnowledgeBaseService, ModelStatus, RecycledDocument, StatsResponse } from './knowledge-base.service';
import { DocumentSort, SortOrder, sortDocuments } from './document-sort';

interface Message { role: 'user' | 'assistant' | 'error'; text: string; source?: string | null; passage?: string | null; citations?: Citation[]; seconds?: number }
interface Session { id: string; title: string; messages: Message[] }

@Component({
  selector: 'app-root',
  imports: [FormsModule],
  templateUrl: './app.html',
  styleUrl: './app.css',
})
export class App implements OnInit, OnDestroy {
  private readonly knowledgeBase = inject(KnowledgeBaseService);
  @ViewChild('fileInput') fileInput?: ElementRef<HTMLInputElement>;
  @ViewChild('chatArea') chatArea?: ElementRef<HTMLElement>;
  readonly documents = signal<DocumentItem[]>([]);
  readonly recycledDocuments = signal<RecycledDocument[]>([]);
  readonly recycleLoading = signal(true);
  readonly recycleBusy = signal(false);
  readonly permanentTarget = signal<RecycledDocument | null>(null);
  readonly emptyBinConfirmation = signal(false);
  readonly sortBy = signal<DocumentSort>('name');
  readonly sortOrder = signal<SortOrder>('ascending');
  readonly sortedDocuments = computed(() => sortDocuments(this.documents(), this.sortBy(), this.sortOrder()));
  readonly connected = signal<boolean | null>(null);
  readonly modelStatus = signal<ModelStatus | null>(null);
  private modelPoll?: ReturnType<typeof setInterval>;
  private checkingModel = false;
  readonly loadingDocs = signal(true);
  readonly uploading = signal(false);
  readonly deleteTarget = signal<DocumentItem | null>(null);
  readonly deleting = signal(false);
  readonly failureQueue = signal<DocumentItem[]>([]);
  readonly activeFailure = computed(() => this.failureQueue()[0] ?? null);
  readonly warningQueue = signal<DocumentItem[]>([]);
  readonly activeWarning = computed(() => this.warningQueue()[0] ?? null);
  readonly warningBusy = signal(false);
  readonly warningError = signal<string | null>(null);
  private readonly notifiedWarnings = new Set<string>();
  readonly chatSaveWarning = signal(false);
  readonly documentsProcessing = computed(() => this.documents().some(doc => doc.status === 'processing'));
  readonly retryingDocument = signal(false);
  readonly retryError = signal<string | null>(null);
  private readonly notifiedFailures = new Set<string>();
  readonly dragging = signal(false);
  readonly notice = signal<{kind: 'success' | 'error'; text: string} | null>(null);
  readonly messages = signal<Message[]>([]);
  readonly asking = signal(false);
  readonly view = signal<'chat' | 'documents' | 'recycle' | 'results'>('chat');

  readonly stats = signal<StatsResponse | null>(null);
  readonly statsLoading = signal(false);
  readonly statsError = signal<string | null>(null);
  readonly sessions = signal<Session[]>([]);
  readonly activeSession = signal<string | null>(null);
  question = '';

  ngOnInit(): void {
    try {
      // Clear earlier chat history once in each browser, without touching documents.
      const resetKey = 'factorymind-history-reset-20261209';
      if (localStorage.getItem(resetKey) !== 'done') {
        localStorage.removeItem('factorymind-sessions');
        localStorage.setItem(resetKey, 'done');
      }
      const saved = JSON.parse(localStorage.getItem('factorymind-sessions') || '[]');
      if (Array.isArray(saved)) this.sessions.set(saved);
    } catch { this.chatSaveWarning.set(true); }
    void this.refresh();
    void this.refreshRecycleBin();
    void this.checkModel();
    this.modelPoll = setInterval(() => {
      void this.checkModel();
      if (this.documents().some(doc => doc.status === 'processing')) void this.refresh();
    }, 3000);
  }

  ngOnDestroy(): void {
    if (this.modelPoll) clearInterval(this.modelPoll);
  }

  async checkModel(): Promise<void> {
    if (this.checkingModel) return;
    this.checkingModel = true;
    try {
      const wasOffline = this.connected() === false;
      this.modelStatus.set((await this.knowledgeBase.health()).embedding_model);
      this.connected.set(true);
      if (wasOffline) { void this.refresh(); void this.refreshRecycleBin(); }
    } catch { this.modelStatus.set(null); this.connected.set(false); }
    finally { this.checkingModel = false; }
  }

  async retryModel(): Promise<void> {
    try {
      this.modelStatus.set('loading');
      await this.knowledgeBase.loadModel();
      await this.checkModel();
    } catch { this.modelStatus.set('error'); }
  }

  newChat(): void {
    if (this.asking()) return;
    this.activeSession.set(null);
    this.messages.set([]);
    this.question = '';
    this.view.set('chat');
  }

  async openSession(session: Session): Promise<void> {
    if (this.asking()) return;

    this.asking.set(true);
    this.activeSession.set(session.id);
    this.messages.set([...session.messages]);
    this.view.set('chat');

    try {
      const data = await this.knowledgeBase.chatHistory(session.id);

      if (data.history.length) {
        const messages: Message[] = [];

        for (const turn of data.history) {
          messages.push({
            role: 'user',
            text: turn.question
          });

          messages.push({
            role: 'assistant',
            text: turn.answer,
            source: turn.sources[0]?.source ?? null,
            passage: turn.sources[0]?.passage ?? null,
            citations: turn.sources,
            seconds: turn.response_time_seconds
          });
        }

        this.messages.set(messages);
        this.saveSession();
      }
    } catch {
      this.notice.set({
        kind: 'error',
        text: 'Could not retrieve backend history. Showing locally saved messages.'
      });
    } finally {
      this.asking.set(false);
      this.scrollChat();
    }
  }

  async deleteSession(id: string): Promise<void> {
    if (this.asking()) return;

    this.asking.set(true);

    try {
      await this.knowledgeBase.deleteChatHistory(id);

      this.sessions.update(
        items => items.filter(session => session.id !== id)
      );

      try {
        localStorage.setItem(
          'factorymind-sessions',
          JSON.stringify(this.sessions())
        );
        this.chatSaveWarning.set(false);
      } catch {
        this.chatSaveWarning.set(true);
      }

      if (this.activeSession() === id) {
        this.activeSession.set(null);
        this.messages.set([]);
        this.question = '';
      }
    } catch (error) {
      this.notice.set({
        kind: 'error',
        text: error instanceof Error
          ? error.message
          : 'Could not delete the conversation.'
      });
    } finally {
      this.asking.set(false);
    }
  }

  private saveSession(): void {
    const id = this.activeSession();
    const messages = this.messages();
    if (!id || !messages.length) return;
    const firstQuestion = messages.find(message => message.role === 'user')?.text || 'New chat';
    const session = { id, title: firstQuestion.length > 38 ? firstQuestion.slice(0, 38) + '…' : firstQuestion, messages: [...messages] };
    this.sessions.update(items => [session, ...items.filter(item => item.id !== id)]);
    try { localStorage.setItem('factorymind-sessions', JSON.stringify(this.sessions())); this.chatSaveWarning.set(false); } catch { this.chatSaveWarning.set(true); }
  }

  openResults(): void {
    this.view.set('results');
    void this.refreshStats();
  }

  async refreshStats(): Promise<void> {
    if (this.statsLoading()) return;

    this.statsLoading.set(true);
    this.statsError.set(null);

    try {
      this.stats.set(await this.knowledgeBase.stats());
    } catch {
      this.statsError.set('Could not load statistics. Check the backend and retry.');
    } finally {
      this.statsLoading.set(false);
    }
  }

  metricPercent(value: number | null | undefined): string {
    return value == null ? 'Not evaluated' : value.toFixed(1) + '%';
  }

  metricSeconds(value: number | null | undefined): string {
    return value == null ? 'Not recorded' : value.toFixed(1) + ' s';
  }

  async refresh(): Promise<void> {
    try {
      const data = await this.knowledgeBase.documents();
      this.documents.update(items => [...data.documents, ...items.filter(item => item.pending)].sort((a, b) => a.name.localeCompare(b.name)));
      for (const doc of data.documents) {
        if (doc.status === 'failed' && !this.notifiedFailures.has(doc.id)) {
          this.notifiedFailures.add(doc.id);
          this.failureQueue.update(items => [...items, doc]);
        }
        if (doc.status === 'ready' && doc.warning && doc.warning_needs_review && !this.notifiedWarnings.has(doc.id)) {
          this.notifiedWarnings.add(doc.id);
          this.warningQueue.update(items => [...items, doc]);
        }
      }
      this.connected.set(true);
    } catch { this.connected.set(false); }
    finally { this.loadingDocs.set(false); }
  }

  async refreshRecycleBin(): Promise<void> {
    try { this.recycledDocuments.set((await this.knowledgeBase.recycleBin()).documents); }
    catch { this.notice.set({ kind: 'error', text: 'Could not load the recycle bin. Check the backend connection.' }); }
    finally { this.recycleLoading.set(false); }
  }

  async restoreDocument(doc: RecycledDocument): Promise<void> {
    if (this.recycleBusy()) return;
    this.recycleBusy.set(true);
    try {
      await this.knowledgeBase.restore(doc.id);
      this.recycledDocuments.update(items => items.filter(item => item.id !== doc.id));
      this.notice.set({ kind: 'success', text: `${doc.name} was restored to the knowledge base.` });
      await this.refresh();
    } catch (error) { this.notice.set({ kind: 'error', text: error instanceof Error ? error.message : 'Could not restore the document.' }); }
    finally { this.recycleBusy.set(false); }
  }

  async confirmPermanentDelete(): Promise<void> {
    const doc = this.permanentTarget();
    if (!doc || this.recycleBusy()) return;
    this.recycleBusy.set(true);
    try {
      await this.knowledgeBase.deletePermanently(doc.id);
      this.recycledDocuments.update(items => items.filter(item => item.id !== doc.id));
      this.permanentTarget.set(null);
      this.notice.set({ kind: 'success', text: `${doc.name} was permanently deleted from FactoryMind.` });
    } catch (error) { this.permanentTarget.set(null); this.notice.set({ kind: 'error', text: error instanceof Error ? error.message : 'Could not delete the document.' }); }
    finally { this.recycleBusy.set(false); }
  }

  async emptyRecycleBin(): Promise<void> {
    if (this.recycleBusy()) return;
    const docs = [...this.recycledDocuments()];
    if (!docs.length) { this.emptyBinConfirmation.set(false); return; }
    this.recycleBusy.set(true);
    const failed: string[] = [];
    let deleted = 0;
    for (const doc of docs) {
      try {
        await this.knowledgeBase.deletePermanently(doc.id);
        this.recycledDocuments.update(items => items.filter(item => item.id !== doc.id));
        deleted++;
      } catch { failed.push(doc.name); }
    }
    this.emptyBinConfirmation.set(false);
    await this.refreshRecycleBin();
    this.notice.set(failed.length
      ? { kind: 'error', text: `${deleted} deleted. Could not delete: ${failed.join(', ')}. Please try again.` }
      : { kind: 'success', text: `${deleted} document${deleted === 1 ? '' : 's'} permanently deleted from FactoryMind.` });
    this.recycleBusy.set(false);
  }

  onFileChange(event: Event): void {
    const input = event.target as HTMLInputElement;
    if (input.files) void this.upload(input.files);
  }

  onDrop(event: DragEvent): void {
    event.preventDefault();
    this.dragging.set(false);
    if (event.dataTransfer?.files) void this.upload(event.dataTransfer.files);
  }

  async upload(files: FileList): Promise<void> {
    if (!files.length || this.uploading()) return;
    if (this.modelStatus() !== 'ready') {
      const message = this.modelStatus() === 'offline' ? 'Start Ollama to index documents.' : this.modelStatus() === 'error' ? 'The embedding model could not load. Check Ollama and retry.' : 'The embedding model is loading. Please wait a moment.';
      this.notice.set({ kind: 'error', text: message });
      if (this.fileInput) this.fileInput.nativeElement.value = '';
      return;
    }
    this.notice.set(null);
    this.uploading.set(true);
    const successes: string[] = [];
    const errors: string[] = [];
    const pending: {file: File; id: string}[] = [];
    for (const file of Array.from(files)) {
      if (file.size === 0 || file.size > 10 * 1024 * 1024) {
        errors.push(`${file.name}: Choose a non-empty document no larger than 10 MB.`);
        continue;
      }
      pending.push({ file, id: `pending-${crypto.randomUUID()}` });
    }
    this.documents.update(items => [...items, ...pending.map(({ file, id }): DocumentItem => ({
      id, name: file.name, pages: null, added_at: null, status: 'processing', pending: true,
    }))].sort((a, b) => a.name.localeCompare(b.name)));
    for (const { file, id } of pending) {
      const timer = setTimeout(() => {
        this.documents.update(items => items.map(item => item.id === id ? { ...item, slowUpload: true } : item));
      }, 5000);
      try {
        const document = await this.knowledgeBase.upload(file);
        this.documents.update(items => [...items.filter(item => item.id !== id && item.id !== document.id), document].sort((a, b) => a.name.localeCompare(b.name)));
        successes.push(file.name);
      }
      catch (error) {
        this.documents.update(items => items.filter(item => item.id !== id));
        errors.push(`${file.name}: ${error instanceof Error ? error.message : 'Upload failed.'}`);
      } finally { clearTimeout(timer); }
    }
    await this.refresh();
    this.notice.set({ kind: errors.length ? 'error' : 'success', text: [...(successes.length ? [`${successes.length} document${successes.length === 1 ? '' : 's'} accepted for indexing.`] : []), ...errors].join(' ') });
    this.uploading.set(false);
    if (this.fileInput) this.fileInput.nativeElement.value = '';
  }

  formatDate(value: string | null): string {
    if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return '—';
    const date = new Date(`${value}T00:00:00Z`);
    return Number.isNaN(date.valueOf()) ? '—' : new Intl.DateTimeFormat('en-GB', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' }).format(date);
  }

  documentStatus(doc: DocumentItem): string {
    if (doc.pending) return 'Uploading';
    if (doc.status === 'ready') return 'Indexed';
    if (doc.status === 'failed') return 'Failed';
    switch (doc.stage) {
      case 'queued': return 'Queued';
      case 'reading': return 'Reading';
      case 'chunking': return 'Chunking';
      case 'embedding': return 'Embedding';
      case 'saving': return 'Saving';
      case 'waiting_ollama': return 'Waiting for Ollama';
      default: return 'Processing';
    }
  }

  showFailure(doc: DocumentItem): void {
    this.retryError.set(null);
    this.failureQueue.update(items => items.some(item => item.id === doc.id) ? items : [...items, doc]);
  }

  showWarning(doc: DocumentItem): void {
    this.warningError.set(null);
    this.warningQueue.update(items => items.some(item => item.id === doc.id) ? items : [...items, doc]);
  }

  async keepPartialDocument(): Promise<void> {
    const doc = this.activeWarning();
    if (!doc || this.warningBusy()) return;
    this.warningBusy.set(true);
    this.warningError.set(null);
    try {
      await this.knowledgeBase.acknowledgeWarning(doc.id);
      this.documents.update(items => items.map(item => item.id === doc.id ? { ...item, warning_needs_review: false } : item));
      this.warningQueue.update(items => items.filter(item => item.id !== doc.id));
    } catch (error) { this.warningError.set(error instanceof Error ? error.message : 'Could not save your choice.'); }
    finally { this.warningBusy.set(false); }
  }

  async retryFailedDocument(): Promise<void> {
    const doc = this.activeFailure();
    if (!doc || this.retryingDocument()) return;
    this.retryingDocument.set(true);
    this.retryError.set(null);
    try {
      await this.knowledgeBase.retryDocument(doc.id);
      this.notifiedFailures.delete(doc.id);
      this.documents.update(items => items.map(item => item.id === doc.id ? { ...item, status: 'processing', stage: 'queued', error: null } : item));
      this.failureQueue.update(items => items.filter(item => item.id !== doc.id));
      await this.refresh();
    } catch (error) {
      this.retryError.set(error instanceof Error ? error.message : 'Could not retry this document.');
    } finally { this.retryingDocument.set(false); }
  }

  async confirmDelete(): Promise<void> {
    const doc = this.deleteTarget();
    if (!doc || this.deleting()) return;
    this.deleting.set(true);
    try {
      await this.knowledgeBase.remove(doc.id);
      this.documents.update(items => items.filter(item => item.id !== doc.id));
      this.failureQueue.update(items => items.filter(item => item.id !== doc.id));
      this.warningQueue.update(items => items.filter(item => item.id !== doc.id));
      this.notifiedFailures.delete(doc.id);
      this.notifiedWarnings.delete(doc.id);
      this.deleteTarget.set(null);
      this.notice.set({ kind: 'success', text: `${doc.name} was moved to the recycle bin.` });
      await this.refreshRecycleBin();
    } catch (error) {
      this.deleteTarget.set(null);
      this.notice.set({ kind: 'error', text: error instanceof Error ? error.message : 'Could not remove the document.' });
    } finally { this.deleting.set(false); }
  }

  async ask(): Promise<void> {
    const value = this.question.trim();

    if (!value || this.asking()) return;

    this.asking.set(true);

    try {
      const currentId = this.activeSession();

      if (currentId && this.messages().length) {
        const saved = await this.knowledgeBase.chatHistory(currentId);

        if (!saved.history.length) {
          this.activeSession.set(null);
          this.messages.set([]);
        }
      }

      if (!this.activeSession()) {
        this.activeSession.set(crypto.randomUUID());
      }
    } catch (error) {
      this.asking.set(false);
      this.notice.set({
        kind: 'error',
        text: 'Could not verify the conversation history. Please try again.'
      });
      return;
    }
    this.question = '';
    this.messages.update(items => [...items, { role: 'user', text: value }]);
    this.saveSession();
    this.asking.set(true);
    const started = performance.now();
    this.scrollChat();
    try {
      const data = await this.knowledgeBase.ask(value, this.activeSession()!);
      this.messages.update(items => [...items, { role: 'assistant', text: data.answer, source: data.source, passage: data.passage, citations: data.citations, seconds: (performance.now() - started) / 1000 }]);
    } catch (error) {
      const text = error instanceof Error && error.message !== 'Failed to fetch' ? error.message : 'Could not reach the backend. Make sure it is running and try again.';
      this.messages.update(items => [...items, { role: 'error', text }]);
    } finally {
      this.asking.set(false);
      this.saveSession();
      this.scrollChat();
    }
  }

  private scrollChat(): void {
    requestAnimationFrame(() => { const area = this.chatArea?.nativeElement; if (area) area.scrollTop = area.scrollHeight; });
  }

  onQuestionKey(event: KeyboardEvent): void {
    if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); void this.ask(); }
  }
}
