<script>
  import { onMount } from "svelte";
  import { rpc } from "./rpc.js";
  import {
    Button,
    Input,
    Card,
    Badge,
    Toggle,
    Select,
    Modal,
    toast,
  } from "./ui/index.js";
  import {
    Puzzle,
    RefreshCw,
    Save,
    Lock,
    Zap,
    RotateCw,
    Play,
    Table,
    Search,
    ChevronLeft,
    ChevronRight,
    ChevronDown,
    ChevronUp,
    AlertTriangle,
    CheckCircle2,
  } from "@lucide/svelte";

  let { onnotify = () => {} } = $props();

  let plugins = $state([]);
  let isLoading = $state(true);
  let drafts = $state({});
  let savedSnapshots = $state({});
  let savingMap = $state({});
  let actionLoading = $state({});

  let confirmModalOpen = $state(false);
  let pendingAction = $state(null);

  let tableStates = $state({});

  function normalizeFieldForDraft(field, rawValue) {
    if (field.type === "bool") return Boolean(rawValue);
    if (field.type === "list[str]") {
      if (Array.isArray(rawValue)) return rawValue.join("\n");
      return rawValue ? String(rawValue) : "";
    }
    if (rawValue === null || rawValue === undefined) return "";
    return rawValue;
  }

  function convertDraftValue(field, rawValue) {
    if (field.type === "bool") return Boolean(rawValue);
    if (field.type === "int") {
      const parsed = Number.parseInt(String(rawValue), 10);
      return Number.isNaN(parsed) ? field.default : parsed;
    }
    if (field.type === "float") {
      const parsed = Number.parseFloat(String(rawValue));
      return Number.isNaN(parsed) ? field.default : parsed;
    }
    if (field.type === "list[str]") {
      if (Array.isArray(rawValue)) {
        return rawValue.map((x) => String(x).trim()).filter(Boolean);
      }
      return String(rawValue ?? "")
        .split(/[\n,]/)
        .map((x) => x.trim())
        .filter(Boolean);
    }
    return String(rawValue ?? "");
  }

  function buildEditablePayload(plugin) {
    const draft = drafts[plugin.name] || {};
    const payload = {};
    for (const field of plugin.schema || []) {
      if (field.mode === "readonly") continue;
      payload[field.name] = convertDraftValue(field, draft[field.name]);
    }
    return payload;
  }

  function isPluginDirty(plugin) {
    const current = JSON.stringify(buildEditablePayload(plugin));
    const saved = savedSnapshots[plugin.name];
    return saved !== undefined && current !== saved;
  }

  function hasEditableFields(plugin) {
    return (plugin.schema || []).some((f) => f.mode !== "readonly");
  }

  function ensureTableState(pluginName) {
    if (!tableStates[pluginName]) {
      tableStates[pluginName] = {
        open: false,
        loading: false,
        search: "",
        page: 1,
        pages: 1,
        total: 0,
        items: [],
      };
    }
    return tableStates[pluginName];
  }

  function formatStatusValue(val) {
    if (val === null || val === undefined) return "—";
    if (typeof val === "boolean") return val ? "Да" : "Нет";
    if (Array.isArray(val)) return val.length ? val.join(", ") : "—";
    if (typeof val === "object") return JSON.stringify(val);
    return String(val);
  }

  function formatCellValue(val) {
    if (val === null || val === undefined || val === "") return "—";
    if (typeof val === "boolean") return val ? "Да" : "Нет";
    if (typeof val === "object") return JSON.stringify(val);
    const s = String(val);
    if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}/.test(s)) {
      const d = new Date(s);
      if (!Number.isNaN(d.getTime())) {
        return d.toLocaleString("ru-RU", {
          day: "2-digit",
          month: "2-digit",
          year: "numeric",
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
        });
      }
    }
    return s;
  }

  async function loadPlugins() {
    isLoading = true;
    try {
      const list = await rpc.call("plugins.list");
      plugins = Array.isArray(list) ? list : [];

      const nextDrafts = {};
      const nextSnapshots = {};
      for (const p of plugins) {
        const d = {};
        const editable = {};
        for (const f of p.schema || []) {
          const val = p.values?.[f.name] ?? f.default;
          d[f.name] = normalizeFieldForDraft(f, val);
          if (f.mode !== "readonly") {
            editable[f.name] = convertDraftValue(f, d[f.name]);
          }
        }
        nextDrafts[p.name] = d;
        nextSnapshots[p.name] = JSON.stringify(editable);
        if (p.table_view && !tableStates[p.name]) {
          tableStates[p.name] = {
            open: false,
            loading: false,
            search: "",
            page: 1,
            pages: 1,
            total: 0,
            items: [],
          };
        }
      }
      drafts = nextDrafts;
      savedSnapshots = nextSnapshots;
    } catch (e) {
      toast.error(`Ошибка загрузки плагинов: ${e.message || e}`);
    } finally {
      isLoading = false;
    }
  }

  async function savePluginSettings(plugin) {
    savingMap[plugin.name] = true;
    try {
      const values = buildEditablePayload(plugin);
      const res = await rpc.call("plugins.save_settings", {
        plugin_name: plugin.name,
        values,
      });
      const liveCount = res?.applied_live?.length || 0;
      const pendingRestart = res?.pending_restart || [];
      if (pendingRestart.length > 0) {
        toast.warning(
          `Настройки «${plugin.title}» сохранены. Применятся после перезапуска: ${pendingRestart.join(", ")}`
        );
      } else if (liveCount > 0) {
        toast.success(`Настройки «${plugin.title}» применены на лету (live).`);
      } else {
        toast.success(`Настройки «${plugin.title}» сохранены.`);
      }
      onnotify(`Плагин ${plugin.name}: настройки сохранены`, "success");
      await loadPlugins();
    } catch (e) {
      toast.error(`Ошибка сохранения «${plugin.title}»: ${e.message || e}`);
    } finally {
      savingMap[plugin.name] = false;
    }
  }

  function triggerAction(plugin, action) {
    if (action.confirm) {
      pendingAction = {
        pluginName: plugin.name,
        pluginTitle: plugin.title,
        action,
      };
      confirmModalOpen = true;
      return;
    }
    executeAction(plugin.name, plugin.title, action);
  }

  async function executeAction(pluginName, pluginTitle, action) {
    const key = `${pluginName}:${action.name}`;
    actionLoading[key] = true;
    try {
      const res = await rpc.call("plugins.run_action", {
        plugin_name: pluginName,
        action_name: action.name,
        params: {},
      });
      const detail =
        res?.result && typeof res.result === "object"
          ? Object.entries(res.result)
              .map(([k, v]) => `${k}: ${formatStatusValue(v)}`)
              .join(", ")
          : "";
      toast.success(
        detail
          ? `«${pluginTitle}» → ${action.label}: ${detail}`
          : `«${pluginTitle}» → ${action.label} выполнено`
      );
      onnotify(`${pluginName}.${action.name} выполнено`, "success");
      await loadPlugins();
      if (tableStates[pluginName]?.open) {
        await queryPluginTable(pluginName, tableStates[pluginName].page);
      }
    } catch (e) {
      toast.error(`Ошибка выполнения «${action.label}»: ${e.message || e}`);
    } finally {
      actionLoading[key] = false;
    }
  }

  async function confirmPendingAction() {
    if (!pendingAction) return;
    const { pluginName, pluginTitle, action } = pendingAction;
    confirmModalOpen = false;
    pendingAction = null;
    await executeAction(pluginName, pluginTitle, action);
  }

  async function toggleTableView(pluginName) {
    const st = ensureTableState(pluginName);
    st.open = !st.open;
    if (st.open && st.items.length === 0) {
      await queryPluginTable(pluginName, 1);
    }
  }

  async function queryPluginTable(pluginName, page = 1) {
    const st = ensureTableState(pluginName);
    st.loading = true;
    st.page = Math.max(1, page);
    try {
      const res = await rpc.call("plugins.table_query", {
        plugin_name: pluginName,
        search: st.search.trim(),
        page: st.page,
        limit: 20,
      });
      st.items = res?.items || [];
      st.total = res?.total ?? st.items.length;
      st.page = res?.page ?? st.page;
      st.pages = res?.pages ?? Math.max(1, Math.ceil(st.total / 20));
    } catch (e) {
      toast.error(`Ошибка загрузки таблицы: ${e.message || e}`);
    } finally {
      st.loading = false;
    }
  }

  onMount(async () => {
    await loadPlugins();
  });
</script>

<div class="space-y-5">
  <div class="flex flex-wrap items-center justify-between gap-3 pb-2 border-b border-border">
    <div>
      <h1 class="text-xl font-bold text-text-bright flex items-center gap-2 m-0">
        <Puzzle size={22} class="text-accent" />
        <span>Плагины и расширения</span>
      </h1>
      <p class="text-xs text-muted mt-1 mb-0">
        Декларативные настройки подключённых плагинов, статус в реальном времени, действия и read-only журналы.
        Поля <code class="bg-bg px-1 rounded">readonly</code> / <code class="bg-bg px-1 rounded">locked_fields</code> защищены политикой приложения.
      </p>
    </div>
    <Button variant="outline" size="sm" onclick={loadPlugins} disabled={isLoading}>
      <RefreshCw size={14} class={isLoading ? "animate-spin" : ""} />
      <span>Обновить</span>
    </Button>
  </div>

  {#if isLoading && plugins.length === 0}
    <Card class="p-8 text-center text-sm text-muted">
      Загрузка списка плагинов...
    </Card>
  {:else if plugins.length === 0}
    <Card class="p-6 border border-border">
      <div class="flex items-start gap-3">
        <Puzzle size={24} class="text-muted shrink-0 mt-0.5" />
        <div class="space-y-2">
          <h3 class="m-0 text-sm font-bold text-text-bright">Плагины не подключены</h3>
          <p class="m-0 text-xs text-muted">
            Подключите нужные расширения через <code class="bg-bg px-1 py-0.5 rounded text-accent">app.use(...)</code> в коде приложения:
          </p>
          <pre class="m-0 p-3 rounded bg-bg border border-border text-xs overflow-x-auto text-text">from pyferro2.plugins import AuditLogPlugin, LoginRateLimitPlugin, RefreshTokenPlugin

app.use(LoginRateLimitPlugin(max_attempts=5, lockout_sec=300))
app.use(AuditLogPlugin(store_in_db=True))</pre>
        </div>
      </div>
    </Card>
  {:else}
    <div class="space-y-4">
      {#each plugins as plugin (plugin.name)}
        {@const statusEntries = Object.entries(plugin.status || {})}
        {@const editable = hasEditableFields(plugin)}
        {@const dirty = isPluginDirty(plugin)}
        {@const tState = tableStates[plugin.name]}
        <Card class="p-4 border border-border space-y-4">
          <!-- Заголовок карточки плагина -->
          <div class="flex flex-wrap items-start justify-between gap-3 pb-3 border-b border-border-subtle">
            <div class="space-y-1 min-w-0">
              <div class="flex flex-wrap items-center gap-2">
                <h2 class="m-0 text-base font-bold text-text-bright">{plugin.title}</h2>
                <code class="text-[0.7rem] px-1.5 py-0.5 rounded bg-bg border border-border-subtle text-muted">
                  {plugin.name}
                </code>
                {#if plugin.status && typeof plugin.status.active === "boolean"}
                  <Badge variant={plugin.status.active ? "success" : "default"}>
                    {#if plugin.status.active}
                      <CheckCircle2 size={11} />
                      <span>Активен</span>
                    {:else}
                      <span>Неактивен</span>
                    {/if}
                  </Badge>
                {/if}
                {#if plugin.pending_restart && plugin.pending_restart.length > 0}
                  <Badge variant="warning">
                    <AlertTriangle size={11} />
                    <span>Применится после перезапуска ({plugin.pending_restart.length})</span>
                  </Badge>
                {/if}
              </div>
              {#if plugin.description}
                <p class="m-0 text-xs text-muted">{plugin.description}</p>
              {/if}
            </div>

            {#if editable}
              <Button
                variant="primary"
                size="sm"
                onclick={() => savePluginSettings(plugin)}
                disabled={!dirty || savingMap[plugin.name]}
              >
                <Save size={14} />
                <span>{savingMap[plugin.name] ? "Сохранение..." : "Сохранить настройки"}</span>
              </Button>
            {/if}
          </div>

          <!-- Живые метрики get_status() -->
          {#if statusEntries.length > 0}
            <div class="flex flex-wrap gap-2">
              {#each statusEntries as [k, v]}
                {#if k !== "active"}
                  <div class="px-2.5 py-1.5 rounded bg-panel-alt border border-border-subtle text-xs">
                    <span class="text-muted mr-1">{k}:</span>
                    <span class="font-semibold text-text-bright font-mono">{formatStatusValue(v)}</span>
                  </div>
                {/if}
              {/each}
            </div>
          {/if}

          <!-- Декларативная форма настроек -->
          {#if plugin.schema && plugin.schema.length > 0}
            <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
              {#each plugin.schema as field (field.name)}
                {@const isReadonly = field.mode === "readonly"}
                {@const isPendingRestart = (plugin.pending_restart || []).includes(field.name)}
                <div
                  class="p-3 rounded border space-y-1.5 {isPendingRestart
                    ? 'border-warning bg-warning-subtle/30'
                    : 'border-border-subtle bg-bg/40'}"
                >
                  <div class="flex flex-wrap items-center justify-between gap-2">
                    <label
                      class="text-xs font-semibold text-text-bright flex items-center gap-1.5"
                      for={`plugin-${plugin.name}-${field.name}`}
                    >
                      <span>{field.label || field.name}</span>
                    </label>
                    <div class="flex items-center gap-1">
                      {#if field.mode === "live"}
                        <Badge variant="success" class="text-[0.65rem] px-1.5 py-0">
                          <Zap size={10} />
                          <span>Live</span>
                        </Badge>
                      {:else if field.mode === "restart"}
                        <Badge variant="warning" class="text-[0.65rem] px-1.5 py-0">
                          <RotateCw size={10} />
                          <span>После перезапуска</span>
                        </Badge>
                      {:else}
                        <Badge variant="default" class="text-[0.65rem] px-1.5 py-0">
                          <Lock size={10} />
                          <span>Только чтение</span>
                        </Badge>
                      {/if}
                    </div>
                  </div>

                  {#if field.description}
                    <p class="m-0 text-[0.7rem] text-muted">{field.description}</p>
                  {/if}

                  <div class="pt-1">
                    {#if field.type === "bool"}
                      <div class="flex items-center gap-2">
                        <Toggle
                          id={`plugin-${plugin.name}-${field.name}`}
                          checked={Boolean(drafts[plugin.name]?.[field.name])}
                          disabled={isReadonly}
                          onchange={(val) => {
                            if (!isReadonly && drafts[plugin.name]) {
                              drafts[plugin.name][field.name] = val;
                            }
                          }}
                        />
                        <span class="text-xs text-muted">
                          {drafts[plugin.name]?.[field.name] ? "Включено" : "Выключено"}
                        </span>
                      </div>
                    {:else if field.type === "int" || field.type === "float"}
                      <Input
                        id={`plugin-${plugin.name}-${field.name}`}
                        type="number"
                        min={field.min ?? undefined}
                        max={field.max ?? undefined}
                        step={field.type === "float" ? "any" : 1}
                        disabled={isReadonly}
                        class="w-full"
                        bind:value={drafts[plugin.name][field.name]}
                      />
                    {:else if field.type === "secret"}
                      <Input
                        id={`plugin-${plugin.name}-${field.name}`}
                        type="password"
                        placeholder="***"
                        disabled={isReadonly}
                        class="w-full font-mono"
                        bind:value={drafts[plugin.name][field.name]}
                      />
                    {:else if field.type === "select"}
                      <Select
                        id={`plugin-${plugin.name}-${field.name}`}
                        options={field.options || []}
                        disabled={isReadonly}
                        class="w-full"
                        bind:value={drafts[plugin.name][field.name]}
                      />
                    {:else if field.type === "list[str]"}
                      <textarea
                        id={`plugin-${plugin.name}-${field.name}`}
                        rows={3}
                        disabled={isReadonly}
                        placeholder="Одно значение на строку"
                        bind:value={drafts[plugin.name][field.name]}
                        class="w-full rounded bg-bg text-text border border-border px-2.5 py-1.5 text-xs font-mono outline-none focus:border-accent focus:ring-2 focus:ring-accent-subtle disabled:opacity-50 disabled:cursor-not-allowed disabled:bg-panel-alt"
                      ></textarea>
                    {:else}
                      <Input
                        id={`plugin-${plugin.name}-${field.name}`}
                        type="text"
                        disabled={isReadonly}
                        class="w-full"
                        bind:value={drafts[plugin.name][field.name]}
                      />
                    {/if}
                  </div>

                  {#if isPendingRestart}
                    <div class="text-[0.68rem] text-warning font-medium">
                      Сохранено новое значение — вступит в силу после перезапуска сервера.
                    </div>
                  {/if}
                </div>
              {/each}
            </div>
          {/if}

          <!-- Действия (actions) -->
          {#if plugin.actions && plugin.actions.length > 0}
            <div class="flex flex-wrap items-center gap-2 pt-3 border-t border-border-subtle">
              <span class="text-[0.7rem] uppercase tracking-wider text-muted mr-1">Действия:</span>
              {#each plugin.actions as action (action.name)}
                {@const loadingKey = `${plugin.name}:${action.name}`}
                <Button
                  variant={action.danger ? "danger" : "outline"}
                  size="sm"
                  title={action.description || action.label}
                  disabled={actionLoading[loadingKey]}
                  onclick={() => triggerAction(plugin, action)}
                >
                  <Play size={13} />
                  <span>{actionLoading[loadingKey] ? "Выполнение..." : action.label}</span>
                </Button>
              {/each}
            </div>
          {/if}

          <!-- Компактная read-only таблица (table_view) -->
          {#if plugin.table_view}
            <div class="pt-3 border-t border-border-subtle">
              <button
                type="button"
                onclick={() => toggleTableView(plugin.name)}
                class="w-full flex items-center justify-between gap-2 px-3 py-2 rounded bg-panel-alt border border-border-subtle hover:border-accent text-xs font-semibold text-text-bright cursor-pointer transition-colors"
              >
                <span class="flex items-center gap-2">
                  <Table size={14} class="text-accent" />
                  <span>{plugin.table_view.title || "Журнал"}</span>
                  {#if tState?.total > 0}
                    <Badge variant="default">{tState.total}</Badge>
                  {/if}
                </span>
                {#if tState?.open}
                  <ChevronUp size={15} class="text-muted" />
                {:else}
                  <ChevronDown size={15} class="text-muted" />
                {/if}
              </button>

              {#if tState?.open}
                <div class="mt-3 space-y-2">
                  <div class="flex flex-wrap items-center justify-between gap-2">
                    {#if plugin.table_view.searchable}
                      <div class="flex items-center gap-2 flex-1 min-w-[220px] max-w-md">
                        <Input
                          placeholder="Поиск..."
                          bind:value={tState.search}
                          class="flex-1"
                          onkeydown={(e) => e.key === "Enter" && queryPluginTable(plugin.name, 1)}
                        />
                        <Button
                          variant="outline"
                          size="sm"
                          onclick={() => queryPluginTable(plugin.name, 1)}
                          disabled={tState.loading}
                        >
                          <Search size={13} />
                          <span>Найти</span>
                        </Button>
                      </div>
                    {:else}
                      <div></div>
                    {/if}

                    <Button
                      variant="outline"
                      size="sm"
                      onclick={() => queryPluginTable(plugin.name, tState.page)}
                      disabled={tState.loading}
                    >
                      <RefreshCw size={13} class={tState.loading ? "animate-spin" : ""} />
                      <span>Обновить</span>
                    </Button>
                  </div>

                  <div class="overflow-x-auto rounded border border-border">
                    <table class="w-full text-xs">
                      <thead>
                        <tr>
                          {#each plugin.table_view.columns || [] as col (col.key)}
                            <th class="text-left whitespace-nowrap">{col.label || col.key}</th>
                          {/each}
                        </tr>
                      </thead>
                      <tbody>
                        {#if tState.loading && tState.items.length === 0}
                          <tr>
                            <td colspan={(plugin.table_view.columns || []).length || 1} class="text-center text-muted py-4">
                              Загрузка...
                            </td>
                          </tr>
                        {:else if tState.items.length === 0}
                          <tr>
                            <td colspan={(plugin.table_view.columns || []).length || 1} class="text-center text-muted py-4">
                              Записей не найдено
                            </td>
                          </tr>
                        {:else}
                          {#each tState.items as row, idx (row.id ?? idx)}
                            <tr>
                              {#each plugin.table_view.columns || [] as col (col.key)}
                                {@const formatted = formatCellValue(row[col.key])}
                                <td class="max-w-[260px] truncate" title={formatted}>
                                  {formatted}
                                </td>
                              {/each}
                            </tr>
                          {/each}
                        {/if}
                      </tbody>
                    </table>
                  </div>

                  <div class="flex items-center justify-between text-xs text-muted pt-1">
                    <span>Всего: {tState.total}</span>
                    <div class="flex items-center gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={tState.page <= 1 || tState.loading}
                        onclick={() => queryPluginTable(plugin.name, tState.page - 1)}
                      >
                        <ChevronLeft size={14} />
                        <span>Назад</span>
                      </Button>
                      <span>Стр. {tState.page} из {Math.max(1, tState.pages)}</span>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={tState.page >= tState.pages || tState.loading}
                        onclick={() => queryPluginTable(plugin.name, tState.page + 1)}
                      >
                        <span>Вперёд</span>
                        <ChevronRight size={14} />
                      </Button>
                    </div>
                  </div>
                </div>
              {/if}
            </div>
          {/if}
        </Card>
      {/each}
    </div>
  {/if}
</div>

<Modal
  open={confirmModalOpen}
  onclose={() => {
    confirmModalOpen = false;
    pendingAction = null;
  }}
  title="Подтверждение действия"
  maxWidth="max-w-md"
>
  {#if pendingAction}
    <div class="space-y-2 text-sm text-text">
      <p class="m-0">
        Выполнить действие <b>«{pendingAction.action.label}»</b> для плагина
        <b>«{pendingAction.pluginTitle}»</b>?
      </p>
      {#if pendingAction.action.description}
        <p class="m-0 text-xs text-muted">{pendingAction.action.description}</p>
      {/if}
    </div>
  {/if}

  {#snippet footer()}
    <Button
      variant="outline"
      onclick={() => {
        confirmModalOpen = false;
        pendingAction = null;
      }}
    >
      Отмена
    </Button>
    <Button
      variant={pendingAction?.action?.danger ? "danger" : "primary"}
      onclick={confirmPendingAction}
    >
      Подтвердить
    </Button>
  {/snippet}
</Modal>
