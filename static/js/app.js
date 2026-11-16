/* SmartHeritage arayüzü: tek sayfa, adres çubuğundaki # ile gezinme.
   #/                yapı listesi
   #/yapi/{id}       yapı paneli
   #/bilesen/{id}    bileşen detayı */
"use strict";

const view = document.getElementById("view");
const dialog = document.getElementById("form-dialog");
const formBody = document.getElementById("form-body");
const toastEl = document.getElementById("toast");

const CLASS_INDEX = { "Çok düşük": 0, "Düşük": 1, "Orta": 2, "Yüksek": 3, "Kritik": 4 };
const SOURCE_LABEL = { sentetik: "Sentetik", gercek: "Gerçek" };
const KIND_LABEL = { denetim: "Denetim", bakim: "Bakım", restorasyon: "Restorasyon" };
const FLAG_STATUS = { bekliyor: "Denetim bekliyor", denetlendi: "Denetlendi", gerekmiyor: "Denetim gerekmiyor" };
const ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"];
let META = null;

// ---------------------------------------------------------------- yardımcılar

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]
  ));
}
const num = (value, digits = 1) =>
  value == null ? "–" : Number(value).toLocaleString("tr-TR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const day = (iso) => (iso ? new Date(iso).toLocaleDateString("tr-TR") : "–");
const intensity = (value) => (value == null ? "tanımlı değil" : ROMAN[Math.round(value)] || value);
const capital = (text) => (text ? text.charAt(0).toLocaleUpperCase("tr-TR") + text.slice(1) : text);
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

function riskBadge(name) {
  return `<span class="risk c${CLASS_INDEX[name]}">${esc(name)}</span>`;
}
function pips(severity) {
  let html = `<span class="pips" aria-hidden="true">`;
  for (let i = 1; i <= 5; i++) html += `<i class="${i <= severity ? "on" : ""}"></i>`;
  return `${html}</span>${severity}/5`;
}
function toast(message) {
  toastEl.textContent = message;
  toastEl.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => toastEl.classList.remove("show"), 3500);
}

async function api(path, options = {}) {
  const init = { method: options.method || "GET", headers: {} };
  if (options.body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(options.body);
  }
  const response = await fetch(`/api${path}`, init);
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    let message = `İstek başarısız oldu (${response.status}).`;
    if (data && typeof data.detail === "string") message = data.detail;
    else if (data && Array.isArray(data.detail)) {
      message = data.detail.map((d) => {
        const field = d.loc.slice(1).join(".");
        return `${field ? `${field}: ` : ""}${d.msg.replace("Value error, ", "")}`;
      }).join("\n");
    }
    throw new Error(message);
  }
  return data;
}

async function loadMeta() {
  if (META) return META;
  const [damageTypes, typologies] = await Promise.all([
    api("/meta/damage-types"), api("/meta/masonry-typologies"),
  ]);
  META = {
    damageTypes,
    typologies,
    damageName: Object.fromEntries(damageTypes.map((t) => [t.code, t.name])),
    typologyName: Object.fromEntries(typologies.map((t) => [t.code, t.name])),
  };
  return META;
}

// ---------------------------------------------------------------- form penceresi

/* fields: [{name, label, type, options, required, min, max, step, value, hint}] */
function openForm(title, fields, submitLabel, onSubmit) {
  const inputs = fields.map((f) => {
    const attrs = [
      `name="${f.name}"`, f.required ? "required" : "",
      f.min != null ? `min="${f.min}"` : "", f.max != null ? `max="${f.max}"` : "",
      f.step != null ? `step="${f.step}"` : "",
    ].join(" ");
    let control;
    if (f.type === "select") {
      const options = f.options.map(([value, label]) =>
        `<option value="${esc(value)}" ${String(f.value) === String(value) ? "selected" : ""}>${esc(label)}</option>`).join("");
      control = `<select ${attrs}>${options}</select>`;
    } else if (f.type === "textarea") {
      control = `<textarea ${attrs} rows="3">${esc(f.value)}</textarea>`;
    } else {
      control = `<input type="${f.type || "text"}" ${attrs} value="${esc(f.value)}">`;
    }
    const hint = f.hint ? `<small>${esc(f.hint)}</small>` : "";
    return `<label class="field"><span>${esc(f.label)}${f.required ? "" : " (isteğe bağlı)"}</span>${control}${hint}</label>`;
  }).join("");

  formBody.innerHTML = `
    <h2>${esc(title)}</h2>
    <p class="form-error" hidden></p>
    ${inputs}
    <div class="form-actions">
      <button type="button" data-close>Vazgeç</button>
      <button type="submit" class="primary">${esc(submitLabel)}</button>
    </div>`;
  const errorEl = formBody.querySelector(".form-error");
  formBody.querySelector("[data-close]").onclick = () => dialog.close();
  formBody.onsubmit = async (event) => {
    event.preventDefault();
    const body = {};
    for (const f of fields) {
      const raw = formBody.elements[f.name].value.trim();
      if (raw === "") { if (f.nullable) body[f.name] = null; continue; }
      body[f.name] = f.type === "number" ? Number(raw) : raw;
    }
    const outOfRange = fields.find((f) => f.type === "number" && body[f.name] != null
      && (Number.isNaN(body[f.name]) || (f.min != null && body[f.name] < f.min) || (f.max != null && body[f.name] > f.max)));
    if (outOfRange) {
      errorEl.textContent = `${outOfRange.label}: ${outOfRange.min} ile ${outOfRange.max} arasında bir sayı girin.`;
      errorEl.hidden = false;
      return;
    }
    const missing = fields.filter((f) => f.required && body[f.name] === undefined);
    if (missing.length) {
      errorEl.textContent = `Doldurulması gereken alan: ${missing.map((f) => f.label).join(", ")}`;
      errorEl.hidden = false;
      return;
    }
    try {
      await onSubmit(body);
      dialog.close();
      await route();
    } catch (error) {
      errorEl.textContent = error.message;
      errorEl.hidden = false;
    }
  };
  dialog.showModal();
}

const SOURCE_FIELD = { name: "data_source", label: "Veri kaynağı", type: "select", required: true,
  options: [["sentetik", "Sentetik (örnek veri)"], ["gercek", "Gerçek (saha kaydı)"]], value: "sentetik" };
const dateField = (name, label) => ({ name, label, type: "datetime-local", hint: "Boş bırakılırsa şu an kullanılır." });

// ---------------------------------------------------------------- tablolar

function priorityTable(items, showStructure) {
  if (!items.length) return `<p class="empty">Henüz bileşen yok. Sıralama, ilk bileşen eklendiğinde oluşur.</p>`;
  const rows = items.map((p) => `
    <tr>
      <td class="num">${p.rank}</td>
      <td><a href="#/bilesen/${p.component_id}">${esc(p.component_name)}</a>
        ${p.pending_seismic_inspection ? `<span class="tag warn">Deprem denetimi bekliyor</span>` : ""}</td>
      ${showStructure ? `<td><a href="#/yapi/${p.structure_id}">${esc(p.structure_name)}</a></td>` : ""}
      <td>${riskBadge(p.risk_class)}</td>
      <td class="num"><strong>${num(p.r)}</strong></td>
      <td class="num">${num(p.r_chronic)}</td>
      <td class="num">${num(p.s)}</td>
      <td class="num">${num(p.d)}</td>
      <td>${esc(p.recommendation)}</td>
    </tr>`).join("");
  return `<div class="table-wrap"><table>
    <thead><tr><th class="num">Sıra</th><th>Bileşen</th>${showStructure ? "<th>Yapı</th>" : ""}<th>Sınıf</th>
      <th class="num">Risk</th><th class="num">Kronik</th><th class="num">Sismik</th><th class="num">Hasar</th><th>Öneri</th></tr></thead>
    <tbody>${rows}</tbody></table></div>`;
}

// ---------------------------------------------------------------- sayfa: yapılar

async function homeView() {
  const [structures, priorities] = await Promise.all([api("/structures"), api("/priorities")]);
  const list = structures.length
    ? `<div class="table-wrap"><table><thead><tr><th>Yapı</th><th>Konum</th><th>Dönem</th><th>Senaryo deprem şiddeti</th></tr></thead><tbody>
        ${structures.map((s) => `<tr><td><a href="#/yapi/${s.id}">${esc(s.name)}</a></td><td>${esc(s.location || "–")}</td>
          <td>${esc(s.period || "–")}</td><td>${intensity(s.scenario_intensity)}</td></tr>`).join("")}
       </tbody></table></div>`
    : `<p class="empty">Henüz kayıtlı yapı yok. İlk yapıyı ekleyin ya da örnek veriyi yüklemek için
        <code>python -m scripts.seed_demo</code> komutunu çalıştırın.</p>`;

  view.innerHTML = `
    <div class="head">
      <div><h1>Yapılar</h1><p class="meta">İzlenen tarihî yapılar ve bileşenlerinin bakım önceliği.</p></div>
      <div class="actions"><button class="primary" id="add-structure">Yapı ekle</button></div>
    </div>
    <section class="panel">${list}</section>
    <section class="panel"><h2>Tüm bileşenlerde bakım önceliği</h2>${priorityTable(priorities.slice(0, 15), true)}</section>`;

  document.getElementById("add-structure").onclick = () => openForm("Yapı ekle", structureFields({}), "Yapıyı ekle",
    async (body) => { const s = await api("/structures", { method: "POST", body }); location.hash = `#/yapi/${s.id}`; toast("Yapı eklendi."); });
}

function structureFields(s) {
  return [
    { name: "name", label: "Yapının adı", required: true, value: s.name },
    { name: "location", label: "Konum", value: s.location, nullable: true },
    { name: "period", label: "Yapım dönemi", value: s.period, nullable: true },
    { name: "materials", label: "Malzemeler", value: s.materials, nullable: true },
    { name: "description", label: "Tarihî ve kültürel özellikler", type: "textarea", value: s.description, nullable: true },
    { name: "scenario_intensity", label: "Senaryo deprem şiddeti (EMS-98, 1–12)", type: "number", min: 1, max: 12, step: 0.5,
      value: s.scenario_intensity, nullable: true, hint: "Yapının bulunduğu yerde beklenen şiddet. Büyüklük (Mw) değildir." },
  ];
}

// ---------------------------------------------------------------- sayfa: yapı paneli

async function structureView(id) {
  const meta = await loadMeta();
  const [dash, events, components] = await Promise.all([
    api(`/structures/${id}/dashboard`), api(`/structures/${id}/seismic-events`), api(`/structures/${id}/components`),
  ]);
  const s = dash.structure;
  const kindOf = Object.fromEntries(components.map((c) => [c.id, c.component_type || ""]));
  const latest = events[0];
  const queue = latest ? await api(`/seismic-events/${latest.id}/inspection-queue`) : [];

  const blocks = components.map((c) => {
    const p = dash.priorities.find((item) => item.component_id === c.id);
    return `<a class="block c${CLASS_INDEX[p.risk_class]}" data-kind="${esc(kindOf[c.id])}" href="#/bilesen/${c.id}">
      <span class="block-top"><span class="block-stone">${Math.round(p.r)}</span></span>
      <span class="block-name">${esc(c.name)}</span>
      <span class="block-class">${esc(p.risk_class)}</span>
      ${p.pending_seismic_inspection ? `<span class="block-flag">Denetim bekliyor</span>` : ""}
    </a>`;
  }).join("");
  const key = Object.keys(CLASS_INDEX).map((name) =>
    `<span>${riskBadge(name)} ${dash.class_counts[name] || 0}</span>`).join("");

  const queueHtml = !latest
    ? `<p class="empty">Kayıtlı deprem yok. Bir deprem kaydedildiğinde her bileşen için beklenen hasar hesaplanır ve denetim sırası burada görünür.</p>`
    : `<p class="meta">Son kayıt: ${day(latest.occurred_at)}, şiddet ${intensity(latest.intensity)}
          ${latest.magnitude ? `, büyüklük ${num(latest.magnitude)}` : ""}
          <span class="tag">${SOURCE_LABEL[latest.data_source]}</span>.
          Beklenen hasar bir tahmindir; denetimde bulunan gerçek hasarı bileşenin sayfasından girin.</p>
       <div class="table-wrap"><table>
        <thead><tr><th>Bileşen</th><th class="num">Beklenen hasar derecesi (0–5)</th><th>Durum</th><th></th></tr></thead>
        <tbody>${queue.map((f) => `<tr>
          <td><a href="#/bilesen/${f.component_id}">${esc(f.component_name)}</a></td>
          <td class="num">${num(f.expected_mu_d, 2)}</td>
          <td>${FLAG_STATUS[f.status]}${f.resolved_at ? ` (${day(f.resolved_at)})` : ""}</td>
          <td>${f.status === "bekliyor" ? `<button class="small" data-resolve="${f.id}">Denetlendi olarak işaretle</button>` : ""}</td>
        </tr>`).join("")}</tbody></table></div>`;

  view.innerHTML = `
    <div class="crumbs"><a href="#/">Yapılar</a> / ${esc(s.name)}</div>
    <div class="head">
      <div><h1>${esc(s.name)}</h1>
        <p class="meta">${esc([s.location, s.period, s.materials].filter(Boolean).join(". "))}${s.description ? `<br>${esc(s.description)}` : ""}</p></div>
      <div class="actions">
        <button class="primary" id="add-component">Bileşen ekle</button>
        <button id="edit-structure">Yapıyı düzenle</button>
        <a class="button" href="/api/structures/${id}/export?format=csv">CSV indir</a>
        <a class="button" href="/api/structures/${id}/export?format=json" target="_blank" rel="noopener">JSON</a>
      </div>
    </div>

    <section class="panel">
      <div class="panel-head"><h2>Bileşenlerin risk durumu</h2>
        <dl class="stats">
          <div><dt>Bileşen</dt><dd>${dash.component_count}</dd></div>
          <div><dt>Aktif hasar</dt><dd>${dash.active_damage_count}</dd></div>
          <div><dt>Bekleyen deprem denetimi</dt><dd>${dash.pending_seismic_inspections}</dd></div>
        </dl></div>
      ${components.length ? `<div class="wall">${blocks}</div>
        <div class="wall-key">${key}</div>` : `<p class="empty">Bu yapıda henüz bileşen yok. Burç, kapı ya da duvar segmenti ekleyerek başlayın.</p>`}
    </section>

    <section class="panel"><h2>Bakım önceliği</h2>${priorityTable(dash.priorities, false)}</section>

    <section class="panel">
      <div class="panel-head"><h2>Deprem</h2>
        <span class="meta" style="margin:0">Senaryo şiddeti: ${intensity(s.scenario_intensity)}</span>
        <button id="add-event">Deprem kaydet</button></div>
      ${queueHtml}
    </section>`;

  document.getElementById("add-component").onclick = () => openForm("Bileşen ekle", [
    { name: "name", label: "Bileşenin adı", required: true },
    { name: "component_type", label: "Türü", type: "select", required: true, value: "burç",
      options: [["burç", "Burç"], ["kapı", "Kapı"], ["duvar", "Duvar segmenti"], ["diğer", "Diğer"]] },
    { name: "masonry_typology", label: "Yığma tipi", type: "select", required: true, value: "masif_tas",
      options: meta.typologies.map((t) => [t.code, t.name]), hint: "Deprem kırılganlığını belirler." },
    { name: "description", label: "Açıklama", type: "textarea" },
  ], "Bileşeni ekle", async (body) => { await api(`/structures/${id}/components`, { method: "POST", body }); toast("Bileşen eklendi."); });

  document.getElementById("edit-structure").onclick = () => openForm("Yapıyı düzenle", structureFields(s), "Değişiklikleri kaydet",
    async (body) => { await api(`/structures/${id}`, { method: "PUT", body }); toast("Değişiklikler kaydedildi."); });

  document.getElementById("add-event").onclick = () => openForm("Deprem kaydet", [
    { name: "intensity", label: "Yapının bulunduğu yerdeki şiddet (EMS-98, 1–12)", type: "number", min: 1, max: 12, step: 0.5, required: true,
      hint: "Büyüklük (Mw) değil, yerel şiddet girilir." },
    { name: "magnitude", label: "Büyüklük (Mw)", type: "number", min: 0, max: 10, step: 0.1 },
    dateField("occurred_at", "Deprem zamanı"),
    { name: "description", label: "Açıklama", type: "textarea" },
    SOURCE_FIELD,
  ], "Depremi kaydet", async (body) => { await api(`/structures/${id}/seismic-events`, { method: "POST", body }); toast("Deprem kaydedildi, denetim sırası oluşturuldu."); });

  view.querySelectorAll("[data-resolve]").forEach((button) => {
    button.onclick = async () => {
      try {
        await api(`/seismic-flags/${button.dataset.resolve}/resolve`, { method: "POST", body: {} });
        toast("Denetlendi olarak işaretlendi.");
        await route();
      } catch (error) { toast(error.message); }
    };
  });
}

// ---------------------------------------------------------------- sayfa: bileşen

const SUB_LABEL = { nem: "nem", donma: "donma-çözülme", termal: "sıcaklık farkı", egilim: "hasar eğilimi", bakim: "bakım gecikmesi" };
const subText = (parts) => Object.entries(parts).map(([k, v]) => `${SUB_LABEL[k]} ${v == null ? "veri yok" : num(v, 0)}`).join(", ");

async function componentView(id) {
  const meta = await loadMeta();
  const component = await api(`/components/${id}`);
  const [structure, risk, history, damages, maintenance, measurements] = await Promise.all([
    api(`/structures/${component.structure_id}`), api(`/components/${id}/risk`),
    api(`/components/${id}/risk/history?step_days=15&start=${isoDaysAgo(540)}`),
    api(`/components/${id}/damages`), api(`/components/${id}/maintenance`),
    api(`/components/${id}/measurements?limit=720`),
  ]);

  const bar = (label, value, sub) => `
    <span>${label}</span><div class="track"><div class="fill" style="width:${Math.max(0, Math.min(100, value || 0))}%"></div></div>
    <span class="value">${num(value)}</span>${sub ? `<span></span><span class="sub">${sub}</span>` : ""}`;

  const damageRows = damages.map((d) => {
    const first = d.observations[0];
    const last = d.observations[d.observations.length - 1];
    const trail = d.observations.map((o) => o.severity).join(" → ");
    return `<tr>
      <td>${esc(meta.damageName[d.type_code] || d.type_code)}
        ${d.seismic_event_id ? `<span class="tag">Deprem sonrası</span>` : ""}</td>
      <td>${pips(last.severity)}</td>
      <td>${esc(trail)}</td>
      <td>${day(first.observed_at)}</td><td>${day(last.observed_at)}</td>
      <td>${d.status === "aktif" ? "Aktif" : `Onarıldı (${day(d.repaired_at)})`}</td>
      <td><span class="tag">${SOURCE_LABEL[d.data_source]}</span></td>
      <td>${d.status === "aktif" ? `<button class="small" data-observe="${d.id}">Gözlem ekle</button>
        <button class="small" data-repair="${d.id}">Onarıldı</button>` : ""}</td>
    </tr>`;
  }).join("");

  const maintenanceRows = maintenance.map((m) => `<tr>
      <td>${day(m.performed_at)}</td><td>${KIND_LABEL[m.kind]}</td><td>${esc(m.description || "–")}</td>
      <td>${esc(m.materials_used || "–")}</td><td><span class="tag">${SOURCE_LABEL[m.data_source]}</span></td></tr>`).join("");

  view.innerHTML = `
    <div class="crumbs"><a href="#/">Yapılar</a> / <a href="#/yapi/${structure.id}">${esc(structure.name)}</a> / ${esc(component.name)}</div>
    <div class="head">
      <div><h1>${esc(component.name)}</h1>
        <p class="meta">${esc([capital(component.component_type), meta.typologyName[component.masonry_typology]].filter(Boolean).join(", "))}${component.description ? `. ${esc(component.description)}` : ""}</p></div>
      <div class="actions">
        <button class="primary" id="add-damage">Hasar ekle</button>
        <button id="add-measurement">Ölçüm ekle</button>
        <button id="add-maintenance">Bakım kaydı ekle</button>
      </div>
    </div>

    <section class="panel score">
      <div><div class="score-number">${num(risk.r)}</div><div class="score-label">${riskBadge(risk.risk_class)}</div></div>
      <p class="score-text">${esc(risk.explanation)}</p>
    </section>

    <div class="cols">
      <section class="panel"><h2>Puanın bileşenleri (0–100)</h2>
        <div class="bars">
          ${bar("Hasar", risk.d, `${damages.filter((d) => d.status === "aktif").length} aktif hasar`)}
          ${bar("Çevre", risk.e, subText(risk.e_parts))}
          ${bar("Zaman", risk.t, subText(risk.t_parts))}
          ${bar("Kronik risk", risk.r_chronic, "0,50 × hasar + 0,30 × çevre + 0,20 × zaman")}
          ${bar("Sismik risk", risk.s, risk.mu_d == null ? "deprem senaryosu tanımlı değil" : `senaryo şiddeti ${intensity(structure.scenario_intensity)}, beklenen hasar derecesi ${num(risk.mu_d, 2)}/5`)}
        </div>
      </section>
      <section class="panel"><h2>Risk puanının zaman içindeki değişimi</h2>
        <div id="chart-risk" class="chart"></div>
        <details><summary>Tablo olarak göster</summary><div class="table-wrap"><table>
          <thead><tr><th>Tarih</th><th class="num">Risk</th><th class="num">Kronik</th><th class="num">Sismik</th><th>Sınıf</th></tr></thead>
          <tbody>${history.map((h) => `<tr><td>${day(h.as_of)}</td><td class="num">${num(h.r)}</td><td class="num">${num(h.r_chronic)}</td>
            <td class="num">${num(h.s)}</td><td>${riskBadge(h.risk_class)}</td></tr>`).join("")}</tbody></table></div></details>
      </section>
    </div>

    <section class="panel"><h2>Hasarlar</h2>
      ${damages.length ? `<div class="table-wrap"><table>
        <thead><tr><th>Tür</th><th>Güncel şiddet</th><th>Şiddetin seyri</th><th>İlk tespit</th><th>Son gözlem</th><th>Durum</th><th>Kaynak</th><th></th></tr></thead>
        <tbody>${damageRows}</tbody></table></div>` : `<p class="empty">Bu bileşende kayıtlı hasar yok. Bir hasar tespit edildiğinde “Hasar ekle” ile kaydedin.</p>`}
    </section>

    <section class="panel"><h2>Çevresel ölçümler</h2>
      ${measurements.length ? `<p class="chart-title">Sıcaklık (°C)</p><div id="chart-temp" class="chart short"></div>
        <p class="chart-title">Bağıl nem (%)</p><div id="chart-hum" class="chart short"></div>`
        : `<p class="empty">Bu bileşen için ölçüm yok. Ölçüm girilene kadar çevresel puan hesaba katılmaz.</p>`}
    </section>

    <section class="panel"><h2>Bakım ve müdahale geçmişi</h2>
      ${maintenance.length ? `<div class="table-wrap"><table>
        <thead><tr><th>Tarih</th><th>Tür</th><th>Yapılan iş</th><th>Kullanılan malzeme</th><th>Kaynak</th></tr></thead>
        <tbody>${maintenanceRows}</tbody></table></div>` : `<p class="empty">Bakım kaydı yok. Kayıt girilene kadar bakım gecikmesi en yüksek değerde sayılır.</p>`}
    </section>`;

  drawRiskChart(history);
  if (measurements.length) drawMeasurementCharts(measurements.slice().reverse());

  document.getElementById("add-damage").onclick = () => openForm("Hasar ekle", [
    { name: "type_code", label: "Hasar türü", type: "select", required: true, options: meta.damageTypes.map((t) => [t.code, t.name]) },
    { name: "severity", label: "Şiddet (1 hafif – 5 çok ağır)", type: "number", min: 1, max: 5, step: 1, required: true },
    dateField("observed_at", "Tespit zamanı"),
    { name: "description", label: "Açıklama", type: "textarea" },
    SOURCE_FIELD,
  ], "Hasarı ekle", async (body) => { await api(`/components/${id}/damages`, { method: "POST", body }); toast("Hasar eklendi."); });

  document.getElementById("add-measurement").onclick = () => openForm("Ölçüm ekle", [
    { name: "temperature_c", label: "Sıcaklık (°C)", type: "number", min: -40, max: 60, step: 0.1 },
    { name: "humidity_pct", label: "Bağıl nem (%)", type: "number", min: 0, max: 100, step: 0.1 },
    dateField("measured_at", "Ölçüm zamanı"),
    { name: "source", label: "Sensör ya da ölçüm yöntemi" },
    SOURCE_FIELD,
  ], "Ölçümü ekle", async (body) => { await api(`/components/${id}/measurements`, { method: "POST", body }); toast("Ölçüm eklendi."); });

  document.getElementById("add-maintenance").onclick = () => openForm("Bakım kaydı ekle", [
    { name: "kind", label: "Tür", type: "select", required: true, value: "bakim",
      options: [["bakim", "Bakım"], ["restorasyon", "Restorasyon"], ["denetim", "Denetim"]] },
    dateField("performed_at", "Yapıldığı zaman"),
    { name: "description", label: "Yapılan iş", type: "textarea" },
    { name: "materials_used", label: "Kullanılan malzeme" },
    SOURCE_FIELD,
  ], "Kaydı ekle", async (body) => { await api(`/components/${id}/maintenance`, { method: "POST", body }); toast("Bakım kaydı eklendi."); });

  view.querySelectorAll("[data-observe]").forEach((button) => {
    button.onclick = () => openForm("Gözlem ekle", [
      { name: "severity", label: "Şiddet (1 hafif – 5 çok ağır)", type: "number", min: 1, max: 5, step: 1, required: true },
      dateField("observed_at", "Gözlem zamanı"),
      { name: "note", label: "Not", type: "textarea" },
    ], "Gözlemi ekle", async (body) => { await api(`/damages/${button.dataset.observe}/observations`, { method: "POST", body }); toast("Gözlem eklendi."); });
  });
  view.querySelectorAll("[data-repair]").forEach((button) => {
    button.onclick = async () => {
      try {
        await api(`/damages/${button.dataset.repair}`, { method: "PUT", body: { status: "onarildi" } });
        toast("Hasar onarıldı olarak işaretlendi.");
        await route();
      } catch (error) { toast(error.message); }
    };
  });
}

function isoDaysAgo(days) {
  const d = new Date(Date.now() - days * 86400000);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 19);
}

// ---------------------------------------------------------------- grafikler

function baseLayout(extra) {
  const ink2 = css("--ink-2");
  return Object.assign({
    font: { family: css("--font"), size: 13, color: ink2 },
    margin: { l: 38, r: 96, t: 8, b: 30 },
    paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
    hovermode: "x unified",
    hoverlabel: { font: { family: css("--font") } },
    xaxis: { showgrid: false, linecolor: css("--rule"), tickformat: "%m.%Y", hoverformat: "%d.%m.%Y" },
    yaxis: { gridcolor: css("--rule"), zeroline: false },
    showlegend: false,
  }, extra);
}
const PLOT_CONFIG = { displayModeBar: false, responsive: true, locale: "tr" };

function drawRiskChart(history) {
  const x = history.map((h) => h.as_of);
  const line = (name, key, color, width) => ({
    name, x, y: history.map((h) => h[key]), mode: "lines", line: { color, width },
    hovertemplate: `%{y:.1f}<extra>${name}</extra>`,
  });
  const thresholds = [[25, "Orta"], [50, "Yüksek"], [75, "Kritik"]];
  Plotly.newPlot("chart-risk", [
    line("Toplam risk", "r", css("--series-1"), 2.5),
    line("Kronik risk", "r_chronic", css("--series-2"), 2),
    line("Sismik risk", "s", css("--series-3"), 2),
  ], baseLayout({
    yaxis: { range: [0, 100], gridcolor: "rgba(0,0,0,0)", zeroline: false, tickvals: [0, 25, 50, 75, 100] },
    showlegend: true,
    legend: { orientation: "h", y: 1.12, x: 0 },
    margin: { l: 38, r: 84, t: 30, b: 30 },
    shapes: thresholds.map(([y]) => ({ type: "line", xref: "paper", x0: 0, x1: 1, y0: y, y1: y,
      line: { color: css("--ink-3"), width: 1, dash: "dot" } })),
    annotations: thresholds.map(([y, label]) => ({ xref: "paper", x: 1, y, text: `${label} eşiği`, showarrow: false,
      xanchor: "left", xshift: 6, yanchor: "middle", font: { size: 11, color: css("--ink-3") } })),
  }), PLOT_CONFIG);
}

function drawMeasurementCharts(rows) {
  const x = rows.map((m) => m.measured_at);
  const single = (target, key, unit, extra) => Plotly.newPlot(target, [{
    x, y: rows.map((m) => m[key]), mode: "lines", line: { color: css("--series-1"), width: 1.5 },
    hovertemplate: `%{y:.1f} ${unit}<extra></extra>`,
  }], baseLayout(Object.assign({ xaxis: { showgrid: false, linecolor: css("--rule"), tickformat: "%d.%m", hoverformat: "%d.%m.%Y %H:%M" } }, extra)), PLOT_CONFIG);

  single("chart-temp", "temperature_c", "°C", {
    shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: 0, y1: 0, line: { color: css("--ink-3"), width: 1, dash: "dot" } }],
    annotations: [{ xref: "paper", x: 1, y: 0, text: "Donma noktası", showarrow: false, xanchor: "left", xshift: 6, yanchor: "middle",
      font: { size: 11, color: css("--ink-3") } }],
  });
  single("chart-hum", "humidity_pct", "%", {
    yaxis: { range: [0, 100], gridcolor: css("--rule"), zeroline: false },
    shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: 75, y1: 75, line: { color: css("--ink-3"), width: 1, dash: "dot" } }],
    annotations: [{ xref: "paper", x: 1, y: 75, text: "Nem eşiği (%75)", showarrow: false, xanchor: "left", xshift: 6, yanchor: "middle",
      font: { size: 11, color: css("--ink-3") } }],
  });
}

// ---------------------------------------------------------------- yönlendirme

async function route() {
  const [, page, id] = (location.hash || "#/").split("/");
  try {
    if (page === "yapi" && id) await structureView(Number(id));
    else if (page === "bilesen" && id) await componentView(Number(id));
    else await homeView();
  } catch (error) {
    view.innerHTML = `<div class="panel"><h2>Sayfa yüklenemedi</h2><p class="empty">${esc(error.message)}</p>
      <p><a href="#/">Yapı listesine dön</a></p></div>`;
  }
}

window.addEventListener("hashchange", () => { route().then(() => { window.scrollTo(0, 0); view.focus({ preventScroll: true }); }); });
route();
