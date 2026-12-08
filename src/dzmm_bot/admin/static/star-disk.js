const prefix = "/api/game/star-disk";
let editor;

export async function loadStarDisk(api) {
  if (!editor) editor = createEditor(api);
  await editor.refresh();
}

function createEditor({requestGame, headers, responseError, downloadBlob, setResult}) {
  const el = id => document.getElementById("star-disk-" + id);
  const form = el("editor"), settings = el("settings");
  const kind = el("kind"), selector = el("row"), preview = el("preview"), diff = el("diff");
  let config, batch = null, generation = 0;
  const post = (url, body, method = "POST") => requestGame(prefix + url, {
    method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
  });

  function discardPreview() {
    generation++;
    batch = null;
    preview.hidden = true;
    el("publish").disabled = true;
  }
  function showRow() {
    discardPreview();
    const row = config.rows.find(item => item.id === selector.value);
    form.elements.name.value = row.name;
    form.elements.content.value = row.content;
    form.elements.content.maxLength = row.kind === "star" ? 300 : 120;
  }
  function showKind() {
    const previous = selector.value;
    selector.replaceChildren(...config.rows.filter(row => row.kind === kind.value)
      .map(row => new Option(row.id + " · " + row.name, row.id)));
    if ([...selector.options].some(option => option.value === previous)) selector.value = previous;
    showRow();
  }
  function previewNotice() {
    el("notice-example").textContent = settings.elements.penalty_notice_template.value
      .replace(/{{|}}|\{([^{}]+)\}/g, (token, variable) => {
        if (token === "{{") return "{";
        if (token === "}}") return "}";
        return config.penalty_notice_variables[variable]?.example ?? token;
      });
  }
  async function refresh() {
    config = await requestGame(prefix + "/config");
    settings.elements.enabled.checked = config.enabled;
    const notice = settings.elements.penalty_notice_template;
    notice.value = config.penalty_notice_template;
    el("notice-variables").replaceChildren(...Object.entries(config.penalty_notice_variables)
      .map(([key, info]) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "variable-pill";
        button.textContent = "{" + key + "}";
        button.title = info.label;
        button.addEventListener("click", () => {
          const token = "{" + key + "}";
          notice.setRangeText(token, notice.selectionStart, notice.selectionEnd, "end");
          notice.focus();
          previewNotice();
        });
        return button;
      }));
    previewNotice();
    el("version").textContent = "已发布版本 " + config.version + " · 修改发布后从新局生效";
    showKind();
  }

  function line(value, tag = "p") {
    const node = document.createElement(tag);
    node.textContent = value;
    return node;
  }
  async function showPreview(read) {
    discardPreview();
    const current = generation;
    const result = await read();
    if (current !== generation) return;
    diff.replaceChildren();
    for (const error of result.errors) {
      diff.append(line([error.sheet, error.row && "第" + error.row + "行", error.column,
        error.message, error.suggestion].filter(Boolean).join(" · ")));
    }
    for (const change of result.changes) {
      const block = document.createElement("article");
      block.append(line(change.id, "strong"), line("发布前　" + change.before.name + "　" + change.before.content),
        line("发布后　" + change.after.name + "　" + change.after.content));
      diff.append(block);
    }
    if (!result.errors.length && !result.changes.length) diff.append(line("内容与当前版本相同。"));
    batch = result.errors.length ? null : result.batch_id;
    el("publish").disabled = !batch;
    preview.hidden = false;
  }
  function action(element, type, run) {
    element.addEventListener(type, async event => {
      event.preventDefault();
      const button = event.submitter || element;
      if (button.disabled) return;
      button.disabled = true;
      try { await run(); }
      catch (error) { setResult(error.message, "error"); }
      finally { button.disabled = button === el("publish") ? !batch : false; }
    });
  }
  kind.addEventListener("change", showKind);
  selector.addEventListener("change", showRow);
  form.addEventListener("input", discardPreview);
  el("file").addEventListener("change", discardPreview);
  settings.elements.penalty_notice_template.addEventListener("input", previewNotice);
  action(settings, "submit", async () => {
    const result = await post("/settings", {enabled: settings.elements.enabled.checked,
      penalty_notice_template: settings.elements.penalty_notice_template.value, settings_version: config.settings_version}, "PUT");
    config.settings_version = result.settings_version;
    setResult("星盘设置已保存", "success");
  });
  action(form, "submit", () => showPreview(() => {
    const rows = config.rows.map(row => row.id === selector.value
      ? {...row, name: form.elements.name.value, content: form.elements.content.value} : row);
    return post("/preview", {base_version: config.version, rows});
  }));
  action(el("import"), "click", () => showPreview(() => {
    const file = el("file").files[0];
    if (!file || !file.name.toLowerCase().endsWith(".xlsx")) throw new Error("请选择 .xlsx 文件");
    if (file.size > 5 * 1024 * 1024) throw new Error("Excel 文件不能超过 5 MB");
    return requestGame(prefix + "/workbook/preview", {method: "POST", body: file,
      headers: {"Content-Type": "application/octet-stream"}});
  }));
  action(el("publish"), "click", async () => {
    if (!batch) return;
    const published = await post("/confirm/" + encodeURIComponent(batch), {});
    discardPreview();
    setResult("已发布内容版本 " + published.version, "success");
    await refresh();
  });
  for (const [id, template] of [["export", false], ["template", true]]) {
    action(el(id), "click", async () => {
      const response = await fetch(prefix + "/workbook?template=" + template, {headers: headers()});
      if (!response.ok) throw new Error(await responseError(response));
      downloadBlob(await response.blob(), template ? "星盘导入模板.xlsx" : "星盘内容.xlsx");
    });
  }
  return {refresh};
}
