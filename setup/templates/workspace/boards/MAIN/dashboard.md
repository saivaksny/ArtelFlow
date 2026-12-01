---
cssclasses: [dashboard-wide]
---

# Доска

Доска собирается из карточек папки `tasks/` рядом. Нужен плагин Obsidian Dataview с включённым JavaScript.

```dataviewjs
const boardFolder = dv.current().file.folder;
let currentSprint = null;
try {
  const raw = await app.vault.adapter.read(`${boardFolder}/_meta.yaml`);
  const match = raw.match(/current_sprint:\s*["']?(.+?)["']?\s*(?:\n|$)/);
  if (match && match[1].trim() !== "null") currentSprint = match[1].trim();
} catch (error) {}

// В карточке исполнитель — id из списка команды, на доске показываем display_name.
// Список команды — domains/project/team.md этого workspace; путь от доски, чтобы
// доска работала и когда хранилище Obsidian открыто выше workspace.
const workspaceRoot = boardFolder.split("/").slice(0, -2).join("/");
const teamPath = (workspaceRoot ? workspaceRoot + "/" : "") + "domains/project/team.md";
const peopleNames = {};
try {
  const roster = await app.vault.adapter.read(teamPath);
  for (const block of roster.matchAll(/`{3}yaml\r?\n([\s\S]*?)\r?\n`{3}/g)) {
    const id = block[1].match(/^id:\s*(.+)$/m);
    const name = block[1].match(/^display_name:\s*(.+)$/m);
    if (id && name) peopleNames[id[1].trim()] = name[1].trim();
  }
} catch (error) {}
const personName = id => peopleNames[id] || id;

const allTasks = dv.pages(`"${boardFolder}/tasks"`)
  .where(page => page.status != null)
  .array();

const tasks = currentSprint
  ? allTasks.filter(page => page.sprint === currentSprint)
  : allTasks.filter(page => !page.sprint);

const title = currentSprint || "Бэклог";
const done = tasks.filter(page => page.status === "closed").length;

const statuses = [
  { id: "open", label: "Открыто", color: "var(--color-green)" },
  { id: "in_progress", label: "В работе", color: "var(--color-blue)" },
  { id: "need_info", label: "Нужна информация", color: "var(--color-orange)" },
  { id: "closed", label: "Закрыто", color: "var(--text-muted)" },
];

const values = raw => raw == null ? [] : Array.isArray(raw) ? raw : raw.array?.() || [raw];
const priority = task => ["high", "normal", "low"].includes(task.priority) ? task.priority : "normal";
const priorityWeight = { high: 3, normal: 2, low: 1 };
const priorityLabel = { high: "↑ Высокий", normal: "Обычный", low: "↓ Низкий" };
const priorityColor = { high: "var(--color-red)", normal: "var(--text-muted)", low: "var(--text-muted)" };
const taskNumber = task => {
  const match = String(task.key || task.file.name).match(/-(\d+)$/);
  return match ? Number(match[1]) : 0;
};

const root = dv.container.createEl("div");
const summary = root.createEl("div");
summary.textContent = `${title} · ${done} / ${tasks.length} закрыто`;
summary.style.cssText = "font-weight:600;margin-bottom:10px;";

const toolbar = root.createEl("div");
toolbar.style.cssText = "display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px;";

const search = toolbar.createEl("input");
search.type = "search";
search.placeholder = "Номер или название задачи";
search.setAttribute("aria-label", "Поиск по номеру и названию задачи");
search.style.cssText = "flex:1 1 220px;min-width:180px;";

function addFilter(label, items, text = item => item) {
  const select = toolbar.createEl("select");
  select.setAttribute("aria-label", label);
  select.style.cssText = "flex:1 1 130px;min-width:120px;max-width:190px;";
  select.createEl("option", { text: label }).value = "";
  for (const item of items) select.createEl("option", { text: text(item) }).value = item;
  return select;
}

const optionsFor = field => [...new Set(tasks.flatMap(task => values(task[field]).map(String)))].sort((a, b) => a.localeCompare(b, "ru"));
const componentFilter = addFilter("Все компоненты", optionsFor("components"));
const tagFilter = addFilter("Все теги", optionsFor("tags"));
const assigneeFilter = addFilter("Все исполнители", optionsFor("assignee"), personName);
const reset = toolbar.createEl("button", { text: "Сбросить" });
reset.type = "button";
reset.addEventListener("click", () => {
  search.value = "";
  componentFilter.value = "";
  tagFilter.value = "";
  assigneeFilter.value = "";
  render();
});

const visibleCount = root.createEl("div");
visibleCount.style.cssText = "font-size:11px;color:var(--text-muted);margin-bottom:10px;";
const scroll = root.createEl("div");
scroll.style.cssText = "overflow-x:auto;";
const board = scroll.createEl("div");
board.style.cssText = "display:grid;grid-template-columns:repeat(4,minmax(220px,1fr));gap:12px;min-width:900px;";

function render() {
  const query = search.value.trim().toLocaleLowerCase("ru");
  const visible = tasks.filter(task => {
    const name = `${task.key || task.file.name} ${task.title || ""}`.toLocaleLowerCase("ru");
    return (!query || name.includes(query))
      && (!componentFilter.value || values(task.components).includes(componentFilter.value))
      && (!tagFilter.value || values(task.tags).includes(tagFilter.value))
      && (!assigneeFilter.value || task.assignee === assigneeFilter.value);
  });
  visibleCount.textContent = `Показано ${visible.length} из ${tasks.length} задач`;
  board.replaceChildren();

  for (const status of statuses) {
    const columnTasks = visible
      .filter(task => task.status === status.id)
      .sort((left, right) =>
        (status.id === "closed" ? 0 : priorityWeight[priority(right)] - priorityWeight[priority(left)])
        || taskNumber(right) - taskNumber(left));
    const column = board.createEl("div");
    column.style.cssText = "background:var(--background-secondary);border-radius:8px;padding:10px;min-width:0;";

    const heading = column.createEl("div");
    heading.textContent = `${status.label} · ${columnTasks.length}`;
    heading.style.cssText = `font-size:12px;font-weight:700;color:${status.color};margin-bottom:10px;`;

    for (const task of columnTasks) {
      const level = priority(task);
      const card = column.createEl("div");
      card.style.cssText = `background:var(--background-primary);border:1px solid var(--background-modifier-border);border-left:3px solid ${priorityColor[level]};border-radius:6px;padding:7px 9px;margin-bottom:7px;min-width:0;`;

      const top = card.createEl("div");
      top.style.cssText = "display:flex;justify-content:space-between;align-items:center;gap:6px;font-size:10px;";
      const key = top.createEl("span");
      key.textContent = task.key || task.file.name;
      key.style.cssText = "font-weight:700;color:var(--text-muted);white-space:nowrap;";
      const priorityMark = top.createEl("span");
      priorityMark.textContent = priorityLabel[level];
      priorityMark.style.cssText = level === "high"
        ? "color:var(--color-red);font-weight:700;border:1px solid var(--color-red);border-radius:4px;padding:1px 4px;white-space:nowrap;"
        : `color:${priorityColor[level]};white-space:nowrap;`;

      const link = card.createEl("a");
      link.textContent = task.title || task.key;
      link.title = task.title || task.key;
      link.setAttribute("data-href", task.file.name);
      link.setAttribute("href", task.file.name);
      link.className = "internal-link";
      link.style.cssText = "display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden;overflow-wrap:anywhere;font-size:12px;line-height:1.35;margin-top:4px;";

      const tags = values(task.tags);
      if (task.assignee || tags.length) {
        const meta = card.createEl("div");
        meta.style.cssText = "display:flex;align-items:center;gap:4px;overflow:hidden;margin-top:6px;font-size:10px;color:var(--text-muted);";
        if (task.assignee) {
          const assignee = meta.createEl("span");
          assignee.textContent = personName(task.assignee);
          assignee.title = personName(task.assignee);
          assignee.style.cssText = "overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:0 1 auto;min-width:0;";
        }
        for (const tag of tags.slice(0, 2)) {
          const chip = meta.createEl("span");
          chip.textContent = tag;
          chip.title = tag;
          chip.style.cssText = "background:var(--background-secondary);border-radius:3px;padding:1px 3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:0 1 auto;min-width:0;";
        }
        if (tags.length > 2) {
          const more = meta.createEl("span");
          more.textContent = `+${tags.length - 2}`;
          more.title = tags.slice(2).join(", ");
          more.style.cssText = "white-space:nowrap;flex:none;";
        }
      }
    }
  }
}

search.addEventListener("input", render);
for (const filter of [componentFilter, tagFilter, assigneeFilter]) filter.addEventListener("change", render);
render();
```
