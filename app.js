"use strict";
(function () {
  const DATA = window.SPORT_DATA || [];

  // 运动家族元数据：label(zh/en), color var, 代表 emoji
  const CATS = {
    hike:  { zh:"徒步·越野", en:"Hike & Trail",  color:"var(--c-hike)",  emoji:"🥾" },
    climb: { zh:"攀登·攀岩", en:"Climb",          color:"var(--c-climb)", emoji:"🧗" },
    water: { zh:"水上·桨类", en:"Paddle",         color:"var(--c-water)", emoji:"🛶" },
    surf:  { zh:"冲浪·风浪", en:"Surf & Wind",    color:"var(--c-surf)",  emoji:"🏄" },
    dive:  { zh:"潜水·水下", en:"Dive",           color:"var(--c-dive)",  emoji:"🤿" },
    snow:  { zh:"冰雪·滑雪", en:"Snow & Ice",     color:"var(--c-snow)",  emoji:"⛷️" },
    air:   { zh:"空中·飞行", en:"Air",            color:"var(--c-air)",   emoji:"🪂" },
    wheel: { zh:"轮上·骑行", en:"Wheels",         color:"var(--c-wheel)", emoji:"🚵" },
    multi: { zh:"多项·极限", en:"Endurance",      color:"var(--c-multi)", emoji:"🏅" },
    camp:  { zh:"营地·探险", en:"Camp & Explore", color:"var(--c-camp)",  emoji:"⛺" },
  };
  const CAT_ORDER = ["hike","climb","water","surf","dive","snow","air","wheel","multi","camp"];

  // 每个家族的 emoji 池，卡片略作变化
  const EMOJI = {
    hike:["🥾","🏔️"], climb:["🧗","🪨"], water:["🛶","🚣"], surf:["🏄","🌊"],
    dive:["🤿","🐠"], snow:["⛷️","🏂"], air:["🪂","🎈"], wheel:["🚵","🚴"],
    multi:["🏅","🤸"], camp:["⛺","🔥"],
  };
  function emojiFor(s){ const p = EMOJI[s.cat]||["⛰️"]; return p[s.id % p.length]; }

  // 难度
  const DIFF = {
    1:{zh:"入门",en:"Beginner"}, 2:{zh:"轻度",en:"Easy"}, 3:{zh:"进阶",en:"Intermediate"},
    4:{zh:"高阶",en:"Advanced"}, 5:{zh:"极限",en:"Extreme"},
  };
  const diffLabel = s => (DIFF[s.diff]||DIFF[3])[lang];
  const diffPips = s => "●".repeat(s.diff) + "○".repeat(5-s.diff);
  const esc = t => String(t).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
  // 收拾冗长的作者串（去「This photo was taken by…」/版权前缀，截到第一个句读，限长）
  function shortAuthor(a){
    if(!a) return "";
    a = a.replace(/^\s*this\s+(photo|image|file|picture)\s+(was\s+)?(taken|created|made)\s+by\s+/i,"")
         .replace(/^\s*(photo(graph)?\s+by\s+|©\s*|copyright\s+©?\s*)/i,"");
    a = a.split(/\s*[,;·]\s*|\.(?=\s)|\bFeel free\b|\bTransferred\b|\bself-?made\b/i)[0].trim();
    a = a.replace(/\s*\(\s*talk\s*\)\s*$/i,"").trim();
    if(a.length>42) a = a.slice(0,40).trim()+"…";
    return a;
  }

  // ---- i18n ----
  const I18N = {
    zh:{ sub:"种户外运动", subtitle:"从山径徒步到翼装飞行的辽阔天地", sports:"项", discs:"形式",
         search:"搜索名称、拼音、形式、环境…", allTerrain:"全部环境", all:"全部",
         sortDefault:"默认", sortName:"按名称", sortDiff:"按难度", sortTerrain:"按环境", random:"随机一项",
         noresults:"未找到符合条件的运动", reset:"重置筛选",
         lDisc:"形式", lDiff:"难度", lTerrain:"环境",
         prev:"← 上一项", next:"下一项 →",
         footer:"按运动家族分类，精选世界上的户外运动", langbtn:"EN" },
    en:{ sub:" Outdoor Sports", subtitle:"From trail hikes to wingsuit flight—the vast outdoors", sports:"sports", discs:"forms",
         search:"Search name, form, terrain…", allTerrain:"All terrains", all:"All",
         sortDefault:"Default", sortName:"By name", sortDiff:"By difficulty", sortTerrain:"By terrain", random:"Random pick",
         noresults:"No sports match your filters", reset:"Reset filters",
         lDisc:"Form", lDiff:"Difficulty", lTerrain:"Terrain",
         prev:"← Prev", next:"Next →",
         footer:"A curated gallery of the world's outdoor sports, organized by family", langbtn:"中" },
  };
  let lang = localStorage.getItem("outdoor-lang") || "zh";

  // ---- state ----
  let activeCat = "";     // "" = 全部
  let terrainFilter = "";
  let sort = "default";
  let query = "";
  let filtered = [];
  let IMG = {};           // _images.json 清单：{id:{ok:true,...}}
  const hasImg = id => IMG[id] && IMG[id].ok;
  let PY = {};            // _pinyin.json 拼音索引：{id:"tubu tu bu tb …"}

  // ---- elements ----
  const $ = id => document.getElementById(id);
  const gallery = $("gallery"), catTabs = $("cat-tabs"), terrainSel = $("terrain-filter"),
        sortSel = $("sort-filter"), searchIn = $("search"), clearBtn = $("clear-search"),
        noResults = $("no-results");

  function nameOf(s){ return lang==="zh" ? s.name : s.name_en; }
  function subOf(s){ return lang==="zh" ? s.name_en : s.name; }
  function gearOf(s){ return lang==="zh" ? s.gear : s.gear_en; }
  function discOf(s){ return lang==="zh" ? s.disc : s.disc_en; }
  function terrainOf(s){ return lang==="zh" ? s.terrain : s.terrain_en; }
  function descOf(s){ return lang==="zh" ? s.desc : s.desc_en; }

  // ---- 环境下拉 ----
  function buildTerrains(){
    const terrains = [...new Set(DATA.map(terrainOf))].sort((a,b)=>a.localeCompare(b));
    const cur = terrainFilter;
    terrainSel.innerHTML = `<option value="">${I18N[lang].allTerrain}</option>` +
      terrains.map(t=>`<option value="${t}">${t}</option>`).join("");
    terrainSel.value = cur;
  }

  // ---- 运动家族标签 ----
  function buildTabs(){
    const counts = {}; DATA.forEach(s=>counts[s.cat]=(counts[s.cat]||0)+1);
    let html = `<button class="cat-tab ${activeCat===""?"active":""}" data-cat="" style="--tabc:var(--accent)">`+
               `<span class="dot"></span>${I18N[lang].all} <span class="cnt">${DATA.length}</span></button>`;
    html += CAT_ORDER.filter(c=>counts[c]).map(c=>{
      const m=CATS[c];
      return `<button class="cat-tab ${activeCat===c?"active":""}" data-cat="${c}" style="--tabc:${m.color}">`+
             `<span class="dot"></span>${lang==="zh"?m.zh:m.en} <span class="cnt">${counts[c]}</span></button>`;
    }).join("");
    catTabs.innerHTML = html;
    catTabs.querySelectorAll(".cat-tab").forEach(t=>t.onclick=()=>{
      activeCat=t.dataset.cat; buildTabs(); apply();
    });
  }

  // ---- 筛选 ----
  function apply(){
    const q = query.trim().toLowerCase();
    filtered = DATA.filter(s=>{
      if(activeCat && s.cat!==activeCat) return false;
      if(terrainFilter && terrainOf(s)!==terrainFilter) return false;
      if(q){
        const hay = `${s.name} ${s.name_en} ${s.disc} ${s.disc_en} ${s.gear} ${s.gear_en} ${s.terrain} ${s.terrain_en} ${PY[s.id]||""}`.toLowerCase();
        if(!hay.includes(q)) return false;
      }
      return true;
    });
    if(sort==="name") filtered.sort((a,b)=>nameOf(a).localeCompare(nameOf(b),lang==="zh"?"zh":"en"));
    else if(sort==="diff") filtered.sort((a,b)=>b.diff-a.diff);
    else if(sort==="terrain") filtered.sort((a,b)=>terrainOf(a).localeCompare(terrainOf(b),lang==="zh"?"zh":"en"));
    else filtered.sort((a,b)=>a.id-b.id);
    render();
  }

  function render(){
    if(!filtered.length){ gallery.innerHTML=""; noResults.style.display="block"; }
    else{
      noResults.style.display="none";
      gallery.innerHTML = filtered.map((s)=>{
        const m=CATS[s.cat];
        const photo = hasImg(s.id) ? `<img class="card-photo" src="images/${s.id}.jpg" alt="" loading="lazy">` : "";
        return `<article class="card" data-id="${s.id}" style="--cardc:${m.color}">`+
          `<div class="card-img"><span class="card-cat">${lang==="zh"?m.zh:m.en}</span>`+
          `<span class="card-diff"><span class="pips">${diffPips(s)}</span></span>`+
          `<span class="card-emoji">${emojiFor(s)}</span>${photo}</div>`+
          `<div class="card-body">`+
            `<div class="card-name">${nameOf(s)}</div>`+
            `<div class="card-en">${subOf(s)}</div>`+
            `<div class="card-gear">${gearOf(s)}</div>`+
            `<div class="card-meta"><span>${discOf(s)}</span><span>${terrainOf(s)}</span></div>`+
          `</div></article>`;
      }).join("");
      gallery.querySelectorAll(".card").forEach(c=>c.onclick=()=>openModal(+c.dataset.id));
    }
    $("shown-count").textContent = filtered.length;
    $("disc-count").textContent = new Set(DATA.map(s=>s.disc_en)).size;
  }

  // ---- modal ----
  let modalId = null;
  function openModal(id){
    const s = DATA.find(x=>x.id===id); if(!s) return;
    modalId = id; const m=CATS[s.cat];
    const box = document.querySelector(".modal-box");
    box.style.setProperty("--cardc", m.color);
    if(hasImg(s.id)){ $("modal-img").innerHTML = `<img src="images/${s.id}.jpg" alt="${nameOf(s)}">`; }
    else { $("modal-img").innerHTML=""; $("modal-img").textContent = emojiFor(s); }
    // 图片署名（Wikimedia / Wikipedia 许可要求）
    const cr = hasImg(s.id) ? (IMG[s.id]||{}).credit : null;
    const crEl = $("modal-credit");
    if(cr && (cr.author!=="—" || cr.license!=="—")){
      const parts = [];
      const au = shortAuthor(cr.author);
      if(au && au!=="—") parts.push(au);
      if(cr.license && cr.license!=="—") parts.push(cr.license);
      crEl.innerHTML = `<span class="cam">📷</span>${esc(parts.join(" · "))}`;
      const link = cr.page || cr.licenseUrl;
      if(link){ crEl.href = link; crEl.style.pointerEvents=""; }
      else { crEl.removeAttribute("href"); }
      crEl.title = (lang==="zh"?"图片来源 · ":"Image source · ") + esc(parts.join(" · "));
    } else { crEl.innerHTML=""; crEl.removeAttribute("href"); }
    $("modal-cat").textContent = lang==="zh"?m.zh:m.en;
    $("modal-name").textContent = nameOf(s);
    $("modal-en").textContent = subOf(s);
    $("modal-gear").textContent = gearOf(s);
    $("modal-desc").textContent = descOf(s);
    $("modal-disc").textContent = discOf(s);
    $("modal-diff").textContent = `${diffPips(s)}  ${diffLabel(s)}`;
    $("modal-terrain").textContent = terrainOf(s);
    const idx = filtered.findIndex(x=>x.id===id);
    $("modal-num").textContent = idx>=0 ? `${idx+1} / ${filtered.length}` : "";
    $("modal").classList.add("open");
  }
  function closeModal(){ $("modal").classList.remove("open"); modalId=null; }
  function step(d){
    const idx = filtered.findIndex(x=>x.id===modalId);
    if(idx<0) return;
    const n = (idx+d+filtered.length)%filtered.length;
    openModal(filtered[n].id);
  }

  // ---- 语言 ----
  function applyLang(){
    const t = I18N[lang];
    document.documentElement.lang = lang==="zh"?"zh-CN":"en";
    $("t-sub").textContent = t.sub;
    $("t-subtitle").textContent = t.subtitle;
    $("t-sports").textContent = t.sports;
    $("t-discs").textContent = t.discs;
    searchIn.placeholder = t.search;
    sortSel.options[0].text=t.sortDefault; sortSel.options[1].text=t.sortName;
    sortSel.options[2].text=t.sortDiff; sortSel.options[3].text=t.sortTerrain;
    $("random-btn").textContent = t.random;
    $("t-noresults").textContent = t.noresults;
    $("reset-btn").textContent = t.reset;
    $("l-disc").textContent=t.lDisc; $("l-diff").textContent=t.lDiff; $("l-terrain").textContent=t.lTerrain;
    $("prev-sport").textContent=t.prev; $("next-sport").textContent=t.next;
    $("t-footer").textContent=t.footer;
    $("lang-toggle").textContent=t.langbtn;
    buildTerrains(); buildTabs(); apply();
  }

  // ---- events ----
  searchIn.addEventListener("input",()=>{ query=searchIn.value; clearBtn.style.display=query?"block":"none"; apply(); });
  clearBtn.onclick=()=>{ searchIn.value=""; query=""; clearBtn.style.display="none"; apply(); };
  terrainSel.onchange=()=>{ terrainFilter=terrainSel.value; apply(); };
  sortSel.onchange=()=>{ sort=sortSel.value; apply(); };
  $("random-btn").onclick=()=>{ if(filtered.length) openModal(filtered[Math.floor(Math.random()*filtered.length)].id); };
  $("modal-close").onclick=closeModal;
  $("modal").onclick=e=>{ if(e.target===$("modal")) closeModal(); };
  $("prev-sport").onclick=()=>step(-1);
  $("next-sport").onclick=()=>step(1);
  $("reset-btn").onclick=()=>{ activeCat="";terrainFilter="";query="";searchIn.value="";clearBtn.style.display="none";buildTabs();buildTerrains();apply(); };
  $("lang-toggle").onclick=()=>{ lang=lang==="zh"?"en":"zh"; localStorage.setItem("outdoor-lang",lang); applyLang(); };
  document.addEventListener("keydown",e=>{
    if(e.key==="Escape") closeModal();
    else if($("modal").classList.contains("open")){ if(e.key==="ArrowLeft")step(-1); if(e.key==="ArrowRight")step(1); }
    else if(e.key==="/"&&document.activeElement!==searchIn){ e.preventDefault(); searchIn.focus(); }
    else if(e.key.toLowerCase()==="r"&&document.activeElement!==searchIn){ $("random-btn").click(); }
  });

  // ---- init ----
  Promise.all([
    fetch("_images.json").then(r=>r.ok?r.json():{}).then(m=>{IMG=m||{};}).catch(()=>{}),
    fetch("_pinyin.json").then(r=>r.ok?r.json():{}).then(m=>{PY=m||{};}).catch(()=>{}),
  ]).finally(applyLang);
})();
