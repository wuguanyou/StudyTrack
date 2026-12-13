let csrf='';
function requestSQL(sql,params=[],mode='read'){
 const xhr=new XMLHttpRequest();xhr.open('POST','/api/sql',false);xhr.setRequestHeader('Content-Type','application/json');xhr.setRequestHeader('X-CSRF-Token',csrf);xhr.send(JSON.stringify({sql,params,mode}));
 const result=JSON.parse(xhr.responseText);if(xhr.status!==200)throw new Error(result.error||'雲端資料讀寫失敗');return result;
}

const DATA = {"CourseTable": {"cols": ["CourseCode", "CourseNumber", "CourseName", "Teacher", "Semester", "Weekday", "Remark"]}, "StudentTable": {"cols": ["RecStd", "StudentName", "StudentID", "StudentDepartment", "ReadingGoals"]}, "EnrollTable": {"cols": ["EnrollID", "RecStd_FK", "CourseCode_FK", "TargetScore", "EnrollStatus"]}, "TaskTable": {"cols": ["TaskID", "EnrollID_FK", "TaskTitle", "Content", "TaskType", "ExpirationDate", "CompletionStatus", "Priority", "EstHours", "DoneDate", "RowVersion"]}, "StudyLogTable": {"cols": ["LogID", "EnrollID_FK", "TaskID_FK", "StudyDate", "Minutes", "ReadingContent", "Reflections", "StudyMethod", "FocusScore", "TaskEnrollID_FK", "RowVersion"]}};
const NOW = new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).format(new Date());
const NUM = new Set(['CourseCode','Weekday','RecStd','ReadingGoals','EnrollID','RecStd_FK','CourseCode_FK','TargetScore','TaskID','EnrollID_FK','Priority','EstHours','LogID','TaskID_FK','Minutes','FocusScore']);
const META = {CourseTable:['課程','115-1 全校真實開課資料'],StudentTable:['學生','每週讀書目標也記在這'],EnrollTable:['修課','學生 × 課程的中間表'],TaskTable:['待辦','作業、考試、報告…'],StudyLogTable:['讀書紀錄','每次讀了多久、多專注']};
let SQL, db;
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

const CHECKS = {
  TaskTable: "CHECK (TaskType IN ('作業','考試','報告','閱讀','其他')), CHECK (CompletionStatus IN ('未完成','進行中','已完成')), CHECK ((CompletionStatus='已完成' AND DoneDate IS NOT NULL) OR (CompletionStatus<>'已完成' AND DoneDate IS NULL)), CHECK (Priority BETWEEN 1 AND 3)",
  StudyLogTable: "CHECK (FocusScore IS NULL OR FocusScore BETWEEN 1 AND 5), CHECK (Minutes BETWEEN 1 AND 1440), CHECK (StudyMethod IN ('自習','讀書會','線上課程','刷題','上課複習'))"
};
function friendlyErr(m){
  if(/CHECK constraint failed/i.test(m)){
    if(/FocusScore/.test(m)) return '被驗證規則擋下：專注度只能填 1 到 5。';
    if(/TaskType/.test(m)) return '被驗證規則擋下：待辦類型只能是 作業／考試／報告／閱讀／其他。';
    if(/StudyMethod/.test(m)) return '被驗證規則擋下：讀書方式只能是 自習／讀書會／線上課程／刷題／上課複習。';
    return '被驗證規則擋下：輸入的值不在允許範圍內。';
  }
  return 'SQL 有錯：' + m;
}
function q(sql,params){ return requestSQL(sql,params||[],'read').rows; }
function exec(sql,params){ return requestSQL(sql,params||[],'write'); }
function toast(m){ const t=$('#toast'); t.textContent=m; t.style.opacity=1; clearTimeout(t._h); t._h=setTimeout(()=>t.style.opacity=0,2200); }
function showSQL(el, sql, params){
  let s = sql.trim().replace(/\n\s+/g,'\n  ');
  (params||[]).forEach(p => { s = s.replace('?', typeof p==='number' ? p : `'${p}'`); });
  $(el).innerHTML = `<span class="h">剛剛執行的 SQL</span>${esc(s)}`;
  $(el).classList.remove('flash'); void $(el).offsetWidth; $(el).classList.add('flash');
}
const fmt = d => d ? d.slice(5,16).replace('-','/') : '';
function dueClass(due){ const days=(new Date(due.replace(' ','T'))-new Date(NOW.replace(' ','T')))/864e5; return days<0?['p-due','已逾期']:days<=3?['p-soon',Math.ceil(days)+' 天內']:['p-ok',Math.ceil(days)+' 天後']; }
function bars(el, rows, label, val, unit='', max){
  const m = max ?? Math.max(...rows.map(r=>r[val]), 0.0001);
  $(el).innerHTML = rows.map((r,i)=>`<div class="bar ${i===0?'top':''}"><span>${esc(r[label])}</span><div class="tr"><div class="fl" style="width:${Math.min(100,r[val]/m*100)}%"></div></div><span class="v">${r[val]}${unit}</span></div>`).join('') || '<p class="muted">沒有資料</p>';
}
function table(rows){
  if(!rows.length) return '<p class="muted small" style="padding:10px">查詢成功，0 筆結果。</p>';
  const cols = Object.keys(rows[0]);
  return `<table><thead><tr>${cols.map(c=>`<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${cols.map(c=>`<td>${esc(r[c])}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
}

/* ---------- 總覽 ---------- */
function renderHome(){
  const c = n => q(`SELECT COUNT(*) n FROM ${n}`)[0].n;
  const open = q(`SELECT COUNT(*) n FROM TaskTable WHERE CompletionStatus<>'已完成'`)[0].n;
  const hrs = q(`SELECT ROUND(COALESCE(SUM(Minutes),0)/60.0) h FROM StudyLogTable`)[0].h;
  $('#stats').innerHTML = [
    [c('StudentTable'),'位學生','StudentTable'],[c('CourseTable'),'門課程','CourseTable'],[c('EnrollTable'),'筆修課','EnrollTable'],
    [c('TaskTable'),'件待辦・'+open+' 件未完成','TaskTable'],[c('StudyLogTable'),'筆讀書紀錄','StudyLogTable'],[hrs,'小時讀書時間','SUM(Minutes)/60']
  ].map(([n,l,src])=>`<div class="card stat"><b>${n}</b><span>${l}</span><small>${src}</small></div>`).join('');
  const due = q(`SELECT s.StudentName, c.CourseName, t.TaskType, t.TaskTitle, t.ExpirationDate FROM ((TaskTable t JOIN EnrollTable e ON t.EnrollID_FK=e.EnrollID) JOIN StudentTable s ON e.RecStd_FK=s.RecStd) JOIN CourseTable c ON e.CourseCode_FK=c.CourseCode WHERE t.CompletionStatus<>'已完成' AND t.ExpirationDate BETWEEN NOW() AND datetime(NOW(),'+7 days') ORDER BY t.ExpirationDate`);
  $('#homeDue').innerHTML = due.slice(0,5).map(r=>`<div class="todo"><span class="box" style="pointer-events:none"></span><div class="t"><div>${esc(r.CourseName)}・${esc(r.TaskTitle)}</div><small>${esc(r.StudentName)}｜${fmt(r.ExpirationDate)}</small></div></div>`).join('') + `<p class="small muted" style="margin:8px 0 0">全班共 <b>${due.length}</b> 件（Q1 查詢）</p>`;
  bars('#homeQ5', q(`SELECT StudyMethod m, ROUND(AVG(FocusScore),2) v FROM StudyLogTable GROUP BY StudyMethod ORDER BY v DESC`), 'm','v','',5);
}

/* ---------- 學生選單 ---------- */
function fillStudents(){
  const opts = q(`SELECT RecStd, StudentID, StudentName, StudentDepartment FROM StudentTable ORDER BY RecStd`).map(s=>`<option value="${s.RecStd}">${esc(s.StudentName)}（${esc(s.StudentDepartment)}）</option>`).join('');
  ['#stuT','#stuS','#stuR','#stuG','#stuC'].forEach(s=>$(s).innerHTML = opts);
}
function courseOpts(stdId){ return q(`SELECT e.EnrollID, c.CourseName FROM EnrollTable e JOIN CourseTable c ON e.CourseCode_FK=c.CourseCode WHERE e.RecStd_FK=? AND e.EnrollStatus='修課中' ORDER BY c.CourseName`,[stdId]).map(r=>`<option value="${r.EnrollID}">${esc(r.CourseName)}</option>`).join(''); }
function refreshCourseSelect(id,stdId){
  const select=$('#'+id),previous=select.value,options=courseOpts(stdId);
  select.innerHTML=options||'<option value="">尚未加選課程，請先搜尋／加選</option>';
  select.disabled=!options;
  if(options&&Array.from(select.options).some(o=>o.value===previous))select.value=previous;
  const form=select.closest('form');
  if(form)form.querySelector('button[type="submit"],button:not([type])').disabled=!options;
  if(id==='tmCourse')$('#tmStart').disabled=!options;
}

/* ---------- 我的待辦 ---------- */
const Q_TASKS = `SELECT t.TaskID, c.CourseName, t.TaskType, t.TaskTitle, t.ExpirationDate, t.Priority, t.CompletionStatus
FROM ((TaskTable AS t
  INNER JOIN EnrollTable AS e ON t.EnrollID_FK = e.EnrollID)
  INNER JOIN StudentTable AS s ON e.RecStd_FK = s.RecStd)
  INNER JOIN CourseTable AS c ON e.CourseCode_FK = c.CourseCode
WHERE s.RecStd = ? AND t.CompletionStatus <> '已完成'
ORDER BY t.ExpirationDate, t.Priority`;
let justDone = new Set();
function renderTasks(){
  const sid = Number($('#stuT').value);
  const rows = q(Q_TASKS,[sid]);
  const done = justDone.size ? q(`SELECT t.TaskID, c.CourseName, t.TaskType, t.TaskTitle, t.ExpirationDate FROM (TaskTable t JOIN EnrollTable e ON t.EnrollID_FK=e.EnrollID) JOIN CourseTable c ON e.CourseCode_FK=c.CourseCode WHERE e.RecStd_FK=? AND t.TaskID IN (${[...justDone].join(',')})`,[sid]) : [];
  $('#taskList').innerHTML = done.map(r=>`<div class="todo done"><input type="checkbox" class="box" checked disabled aria-label="已完成"><div class="t"><div><span class="type">${esc(r.TaskType)}</span>${esc(r.TaskTitle)}</div><small>${esc(r.CourseName)}</small></div><span class="pill p-done">剛完成</span></div>`).join('') +
    rows.map(r=>{ const [cls,txt]=dueClass(r.ExpirationDate); return `<div class="todo"><input type="checkbox" class="box" data-id="${r.TaskID}" id="tk${r.TaskID}" aria-label="完成 ${esc(r.TaskTitle)}"><label class="t" for="tk${r.TaskID}" style="color:inherit;font-size:inherit;display:block"><div><span class="type">${esc(r.TaskType)}</span>${esc(r.TaskTitle)}</div><small>${esc(r.CourseName)}｜截止 ${fmt(r.ExpirationDate)}｜優先 ${r.Priority}｜${esc(r.CompletionStatus)}</small></label><span class="pill ${cls}">${txt}</span></div>`; }).join('') || '<p class="muted">全部完成了！</p>';
  refreshCourseSelect('atCourse',sid);
}
document.addEventListener('change', e=>{
  if(e.target.matches('#taskList .box[data-id]')){
    const id = Number(e.target.dataset.id);
    const sql = `UPDATE TaskTable\nSET CompletionStatus = '已完成', DoneDate = NOW()\nWHERE TaskID = ?`;
    const row=e.target.closest('.todo'); row.classList.add('leaving');
    try{ exec(sql,[id]); }catch(err){ row.classList.remove('leaving'); e.target.checked=false; toast('尚未儲存：'+err.message); return; } justDone.add(id); showSQL('#logT', sql, [id]); toast('已標成完成');
    setTimeout(()=>{ renderTasks(); renderHome(); renderRemind(); renderRewards(); renderCalendar(); }, 420);
  }
});
$('#stuT').addEventListener('change', ()=>{ justDone.clear(); renderTasks(); });
$('#addTask').addEventListener('submit', e=>{
  e.preventDefault();
  const p = [Number($('#atCourse').value), $('#atType').value, $('#atTitle').value.trim(), $('#atDue').value.replace('T',' ')+':00', Number($('#atPri').value), Number($('#atHrs').value)];
  const sql = `INSERT INTO TaskTable (EnrollID_FK, TaskType, TaskTitle, ExpirationDate, Priority, EstHours, CompletionStatus)\nVALUES (?, ?, ?, ?, ?, ?, '未完成')`;
  exec(sql,p); showSQL('#logT', sql, p); toast('已新增待辦'); renderTasks(); renderHome(); renderRemind(); renderCalendar();
});

/* ---------- 讀書紀錄 ---------- */
function renderStudy(){
  const sid = Number($('#stuS').value);
  const g = q(`SELECT s.ReadingGoals goal, ROUND(COALESCE(SUM(l.Minutes),0)/60.0,1) h FROM StudentTable s LEFT JOIN EnrollTable e ON e.RecStd_FK=s.RecStd LEFT JOIN StudyLogTable l ON l.EnrollID_FK=e.EnrollID AND l.StudyDate >= datetime(NOW(),'-7 days') WHERE s.RecStd=? GROUP BY s.ReadingGoals`,[sid])[0];
  const pct = Math.round(g.h/g.goal*100);
  $('#goal').innerHTML = `<div style="display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap"><span><b style="font-size:26px;font-family:var(--mono)">${g.h}</b> / ${g.goal} 小時</span><span class="pill ${pct>=100?'p-done':pct>=60?'p-soon':'p-due'}">達成 ${pct}%</span></div><div class="meter" style="margin-top:8px"><i style="width:${Math.min(100,pct)}%"></i></div>`;
  bars('#perCourse', q(`SELECT c.CourseName n, ROUND(SUM(l.Minutes)/60.0,1) h FROM (StudyLogTable l JOIN EnrollTable e ON l.EnrollID_FK=e.EnrollID) JOIN CourseTable c ON e.CourseCode_FK=c.CourseCode WHERE e.RecStd_FK=? GROUP BY c.CourseName ORDER BY h DESC`,[sid]),'n','h',' 小時');
  refreshCourseSelect('alCourse',sid);
}
$('#stuS').addEventListener('change', renderStudy);
$('#addLog').addEventListener('submit', e=>{
  e.preventDefault();
  const p = [Number($('#alCourse').value), Number($('#alMin').value), $('#alMethod').value, Number($('#alFocus').value)];
  const sql = `INSERT INTO StudyLogTable (EnrollID_FK, StudyDate, Minutes, StudyMethod, FocusScore)\nVALUES (?, NOW(), ?, ?, ?)`;
  exec(sql,p); showSQL('#logS', sql, p); toast('已記錄讀書時間'); renderStudy(); renderInsights(); renderHome(); renderRewards(); renderCalendar();
});

/* ---------- 數據分析 ---------- */
function renderInsights(){
  bars('#q3', q(`SELECT c.CourseName n, ROUND(SUM(CASE WHEN t.DoneDate > t.ExpirationDate THEN 1 ELSE 0 END)*100.0/COUNT(t.TaskID),1) r FROM (TaskTable t JOIN EnrollTable e ON t.EnrollID_FK=e.EnrollID) JOIN CourseTable c ON e.CourseCode_FK=c.CourseCode WHERE t.CompletionStatus='已完成' GROUP BY c.CourseName HAVING COUNT(t.TaskID)>=5 ORDER BY r DESC LIMIT 10`),'n','r','%',100);
  const q4 = q(`SELECT s.StudentName n, ROUND(SUM(l.Minutes)/60.0/s.ReadingGoals*100) r FROM (StudyLogTable l JOIN EnrollTable e ON l.EnrollID_FK=e.EnrollID) JOIN StudentTable s ON e.RecStd_FK=s.RecStd WHERE l.StudyDate >= datetime(NOW(),'-7 days') GROUP BY s.StudentName, s.ReadingGoals ORDER BY r DESC LIMIT 10`);
  bars('#q4', q4,'n','r','%', Math.max(100, ...q4.map(r=>r.r)));
  $('#q5t').innerHTML = table(q(`SELECT StudyMethod AS 讀書方式, COUNT(*) AS 次數, ROUND(AVG(FocusScore),2) AS 平均專注度, ROUND(AVG(Minutes)) AS 平均分鐘 FROM StudyLogTable GROUP BY StudyMethod ORDER BY 3 DESC`));
  const q7 = q(`SELECT t.TaskTitle AS 待辦, t.EstHours AS 預估小時, ROUND(SUM(l.Minutes)/60.0,1) AS 實際小時, ROUND(SUM(l.Minutes)/60.0 - t.EstHours,1) AS 差距 FROM TaskTable t JOIN StudyLogTable l ON l.TaskID_FK=t.TaskID GROUP BY t.TaskID, t.TaskTitle, t.EstHours ORDER BY 4 DESC`);
  const under = q7.filter(r=>r['差距']>0).length;
  $('#q7s').innerHTML = `<p style="margin:0"><b style="font-family:var(--mono);font-size:22px">${q7.length}</b> 件待辦裡，有 <b>${under}</b> 件實際花的時間比預估多。</p>`;
  $('#q7t').innerHTML = table(q7);
}

/* ---------- SQL 實驗室 ---------- */
const PRESETS = [
 ['Q1 未來 7 天到期', `SELECT s.StudentName AS 姓名, c.CourseName AS 課程, t.TaskType AS 類型,
       t.TaskTitle AS 待辦, t.ExpirationDate AS 截止時間, t.CompletionStatus AS 狀態
FROM ((TaskTable AS t
  INNER JOIN EnrollTable AS e ON t.EnrollID_FK = e.EnrollID)
  INNER JOIN StudentTable AS s ON e.RecStd_FK = s.RecStd)
  INNER JOIN CourseTable AS c ON e.CourseCode_FK = c.CourseCode
WHERE t.CompletionStatus <> '已完成'
  AND t.ExpirationDate BETWEEN NOW() AND datetime(NOW(), '+7 days')
ORDER BY t.ExpirationDate;`],
 ['Q2 各科讀書時數', `SELECT s.StudentName AS 姓名, c.CourseName AS 課程,
       ROUND(SUM(l.Minutes) / 60.0, 1) AS 讀書小時
FROM ((StudyLogTable AS l
  INNER JOIN EnrollTable AS e ON l.EnrollID_FK = e.EnrollID)
  INNER JOIN StudentTable AS s ON e.RecStd_FK = s.RecStd)
  INNER JOIN CourseTable AS c ON e.CourseCode_FK = c.CourseCode
GROUP BY s.StudentName, c.CourseName
ORDER BY s.StudentName, 3 DESC;`],
 ['Q3 遲交率', `SELECT c.CourseName AS 課程, COUNT(t.TaskID) AS 已完成數,
       SUM(IIF(t.DoneDate > t.ExpirationDate, 1, 0)) AS 遲交數,
       ROUND(SUM(IIF(t.DoneDate > t.ExpirationDate, 1, 0)) * 100.0 / COUNT(t.TaskID), 1) AS 遲交率
FROM (TaskTable AS t
  INNER JOIN EnrollTable AS e ON t.EnrollID_FK = e.EnrollID)
  INNER JOIN CourseTable AS c ON e.CourseCode_FK = c.CourseCode
WHERE t.CompletionStatus = '已完成'
GROUP BY c.CourseName
HAVING COUNT(t.TaskID) >= 5
ORDER BY 4 DESC;`],
 ['Q4 目標達成率', `SELECT s.StudentName AS 姓名, s.ReadingGoals AS 每週目標小時,
       ROUND(SUM(l.Minutes) / 60.0, 1) AS 近七天小時,
       ROUND(SUM(l.Minutes) / 60.0 / s.ReadingGoals * 100, 0) AS 達成率
FROM (StudyLogTable AS l
  INNER JOIN EnrollTable AS e ON l.EnrollID_FK = e.EnrollID)
  INNER JOIN StudentTable AS s ON e.RecStd_FK = s.RecStd
WHERE l.StudyDate >= datetime(NOW(), '-7 days')
GROUP BY s.StudentName, s.ReadingGoals
ORDER BY 4 DESC;`],
 ['Q5 最專注的方式', `SELECT StudyMethod AS 讀書方式, COUNT(*) AS 次數,
       ROUND(AVG(FocusScore), 2) AS 平均專注度,
       ROUND(AVG(Minutes), 0) AS 平均分鐘
FROM StudyLogTable
GROUP BY StudyMethod
ORDER BY 3 DESC;`],
 ['Q6 落後清單', `SELECT s.StudentName AS 姓名, c.CourseName AS 課程, t.TaskTitle AS 待辦,
       t.ExpirationDate AS 截止時間,
       CAST(julianday(NOW()) - julianday(t.ExpirationDate) AS INT) AS 已逾期天數
FROM ((TaskTable AS t
  INNER JOIN EnrollTable AS e ON t.EnrollID_FK = e.EnrollID)
  INNER JOIN StudentTable AS s ON e.RecStd_FK = s.RecStd)
  INNER JOIN CourseTable AS c ON e.CourseCode_FK = c.CourseCode
WHERE t.CompletionStatus <> '已完成' AND t.ExpirationDate < NOW()
ORDER BY t.ExpirationDate;`],
 ['Q7 預估 vs 實際', `SELECT t.TaskID AS 待辦編號, t.TaskTitle AS 待辦, t.EstHours AS 預估小時,
       ROUND(SUM(l.Minutes) / 60.0, 1) AS 實際小時,
       ROUND(SUM(l.Minutes) / 60.0 - t.EstHours, 1) AS 差距
FROM TaskTable AS t INNER JOIN StudyLogTable AS l ON l.TaskID_FK = t.TaskID
GROUP BY t.TaskID, t.TaskTitle, t.EstHours
ORDER BY 5 DESC;`],
 ['Q8 查課程（5071 門）', `SELECT CourseCode AS 內部編號, CourseNumber AS 課程代碼, CourseName AS 課程名稱, Teacher AS 授課教師, Weekday AS 星期
FROM CourseTable
WHERE CourseName LIKE '%英文%'
ORDER BY CourseName, CourseCode;`],
 ['驗證規則測試：專注度 9', `-- 故意輸入不合規定的專注度 9（規定只能 1 到 5）
INSERT INTO StudyLogTable (EnrollID_FK, StudyDate, Minutes, StudyMethod, FocusScore)
VALUES (1, NOW(), 60, '自習', 9);`],
 ['U3 快到期自動調優先', `UPDATE TaskTable
SET Priority = 1
WHERE CompletionStatus = '未完成'
  AND ExpirationDate BETWEEN NOW() AND datetime(NOW(), '+3 days');`]
];
function runSQL(){
  const sql = $('#sqlbox').value; const t0 = performance.now();
  try{
    const result=requestSQL(sql,[],'lab');const res=result.columns.length?[{columns:result.columns,values:result.rows.map(r=>result.columns.map(c=>r[c]))}]:[]; const ms = (performance.now()-t0).toFixed(1);
    if(!res.length){ const n = result.changed; $('#sqlOut').innerHTML = `<p class="small">執行成功，影響 <b>${n}</b> 筆資料。</p>`; $('#sqlMeta').textContent = `${ms} ms`; renderAll(); return; }
    const r = res[res.length-1];
    const rows = r.values.map(v=>Object.fromEntries(r.columns.map((c,i)=>[c,v[i]])));
    $('#sqlOut').innerHTML = `<div class="tbl">${table(rows)}</div>`;
    $('#sqlMeta').textContent = `${rows.length} 筆・${ms} ms`;
  }catch(err){ $('#sqlOut').innerHTML = `<div class="card" style="border-color:var(--bad)"><p class="err" style="font-size:16px;font-family:var(--body);font-weight:600;margin:0">⛔ ${esc(friendlyErr(err.message))}</p><p class="muted small" style="margin:6px 0 0">資料庫原始訊息：<code>${esc(err.message)}</code></p></div>`; $('#sqlMeta').textContent='這筆資料沒有被寫進去'; }
}
function setPreset(i){
  $('#sqlbox').value = PRESETS[i][1];
  document.querySelectorAll('#presets button').forEach((b,j)=>b.setAttribute('aria-pressed', j===i));
  runSQL();
}
$('#runBtn').addEventListener('click', runSQL);
$('#sqlbox').addEventListener('keydown', e=>{ if((e.metaKey||e.ctrlKey)&&e.key==='Enter') runSQL(); });

/* ---------- 提醒 ---------- */
let audioCtx;
function chime(times=3){
  try{ audioCtx = audioCtx || new (window.AudioContext||window.webkitAudioContext)();
    for(let k=0;k<times;k++){ [880,1175].forEach((f,j)=>{ const o=audioCtx.createOscillator(), g=audioCtx.createGain(); o.type='sine'; o.frequency.value=f;
      const t0=audioCtx.currentTime+k*0.7+j*0.18; g.gain.setValueAtTime(0.0001,t0); g.gain.exponentialRampToValueAtTime(0.25,t0+0.02); g.gain.exponentialRampToValueAtTime(0.0001,t0+0.5);
      o.connect(g).connect(audioCtx.destination); o.start(t0); o.stop(t0+0.55); }); }
  }catch(e){}
  const b=$('#bell'); if(b){ b.classList.remove('ring'); void b.offsetWidth; b.classList.add('ring'); }
}
const Q_REMIND = `SELECT t.TaskID, c.CourseName, t.TaskType, t.TaskTitle, t.ExpirationDate, t.Priority,
       ROUND((julianday(t.ExpirationDate) - julianday(NOW())) * 24, 1) AS 剩餘小時
FROM (TaskTable AS t
  INNER JOIN EnrollTable AS e ON t.EnrollID_FK = e.EnrollID)
  INNER JOIN CourseTable AS c ON e.CourseCode_FK = c.CourseCode
WHERE e.RecStd_FK = ?
  AND t.CompletionStatus <> '已完成'
  AND t.ExpirationDate <= datetime(NOW(), '+' || ? || ' hours')
ORDER BY t.ExpirationDate`;
function renderRemind(){
  const sid=Number($('#stuR').value), win=Number($('#remWin').value);
  const rows=q(Q_REMIND,[sid,win]);
  const late=rows.filter(r=>r['剩餘小時']<0), soon=rows.filter(r=>r['剩餘小時']>=0);
  const name=q(`SELECT StudentName n FROM StudentTable WHERE RecStd=?`,[sid])[0].n;
  $('#alarmText').innerHTML = soon.length||late.length
    ? `<b>${esc(name)}，有 ${soon.length} 件待辦在 ${win>=168?'7 天':win>=72?'3 天':'24 小時'}內到期</b>${late.length?`<div class="small" style="color:var(--bad)">另外有 ${late.length} 件已經逾期</div>`:''}<div class="small muted">${soon[0]?`最近的是「${esc(soon[0].CourseName)}・${esc(soon[0].TaskTitle)}」，剩 ${soon[0]['剩餘小時']} 小時`:''}</div>`
    : `<b>${esc(name)}，目前沒有快到期的待辦</b>`;
  $('#remList').innerHTML = rows.map(r=>{ const h=r['剩餘小時']; const cls=h<0?'p-due':h<=24?'p-soon':'p-ok'; const txt=h<0?`逾期 ${Math.ceil(-h/24)} 天`:h<=24?`剩 ${h} 小時`:`剩 ${Math.floor(h/24)} 天`;
    return `<div class="todo"><span style="font-size:18px">${h<0?'⚠️':h<=24?'⏰':'🔔'}</span><div class="t"><div><span class="type">${esc(r.TaskType)}</span>${esc(r.TaskTitle)}</div><small>${esc(r.CourseName)}｜截止 ${fmt(r.ExpirationDate)}｜優先 ${r.Priority}</small></div><span class="pill ${cls}">${txt}</span></div>`; }).join('') || '<p class="muted">沒有需要提醒的待辦。</p>';
  refreshCourseSelect('tmCourse',sid);
  showSQL('#logR', Q_REMIND, [sid, String(win)]);
}
$('#stuR').addEventListener('change', renderRemind);
$('#remWin').addEventListener('change', renderRemind);
$('#ringBtn').addEventListener('click', ()=>{ chime(3); toast('⏰ 提醒：'+($('#alarmText b')?.textContent||'')); });
let tmLeft=0, tmTotal=0, tmH=null;
const pad=n=>String(n).padStart(2,'0');
function tmShow(){ $('#timerTxt').textContent = pad(Math.floor(tmLeft/60))+':'+pad(tmLeft%60); }
$('#tmLen').addEventListener('change', ()=>{ if(!tmH){ tmLeft=Number($('#tmLen').value); tmShow(); } });
$('#tmStart').addEventListener('click', ()=>{
  if(tmH) return; tmTotal=tmLeft=Number($('#tmLen').value); tmShow(); chime(1);
  tmH=setInterval(()=>{ tmLeft--; tmShow(); if(tmLeft<=0){ clearInterval(tmH); tmH=null; chime(3);
    const mins = tmTotal>=60 ? Math.round(tmTotal/60) : 25;
    const p=[Number($('#tmCourse').value), mins, '自習', 5];
    const sql=`INSERT INTO StudyLogTable (EnrollID_FK, StudyDate, Minutes, StudyMethod, FocusScore)\nVALUES (?, NOW(), ?, ?, ?)`;
    exec(sql,p); showSQL('#logR', sql, p); toast(`⏰ 時間到！已記錄 ${mins} 分鐘讀書紀錄`); renderStudy(); renderRewards(); renderHome(); } },1000);
});
$('#tmStop').addEventListener('click', ()=>{ clearInterval(tmH); tmH=null; tmLeft=Number($('#tmLen').value); tmShow(); });

/* ---------- 獎勵 ---------- */
const Q_POINTS = `SELECT s.RecStd, s.StudentName,
  (SELECT COALESCE(SUM(CASE WHEN t.DoneDate <= t.ExpirationDate THEN 10 ELSE 3 END),0)
     FROM TaskTable t JOIN EnrollTable e ON t.EnrollID_FK = e.EnrollID
     WHERE e.RecStd_FK = s.RecStd AND t.CompletionStatus = '已完成') AS 待辦點數,
  (SELECT COALESCE(SUM(CAST(l.Minutes / 30 AS INT) + CASE WHEN l.FocusScore = 5 THEN 2 ELSE 0 END),0)
     FROM StudyLogTable l JOIN EnrollTable e ON l.EnrollID_FK = e.EnrollID
     WHERE e.RecStd_FK = s.RecStd) AS 讀書點數
FROM StudentTable AS s`;
const LEVELS=[[0,'新手'],[100,'上路'],[200,'穩定'],[350,'自律'],[500,'學霸'],[700,'傳說']];
function levelOf(p){ let i=0; while(i+1<LEVELS.length && p>=LEVELS[i+1][0]) i++; return i; }
function streakOf(sid){
  const days=q(`SELECT DISTINCT date(l.StudyDate) d FROM StudyLogTable l JOIN EnrollTable e ON l.EnrollID_FK=e.EnrollID WHERE e.RecStd_FK=? AND l.StudyDate<=NOW() ORDER BY d DESC`,[sid]).map(r=>r.d);
  const set=new Set(days); let cur=0; let d=new Date(NOW.slice(0,10)+'T00:00:00');
  const iso=x=>x.getFullYear()+'-'+pad(x.getMonth()+1)+'-'+pad(x.getDate());
  if(!set.has(iso(d))){ d.setDate(d.getDate()-1); }
  while(set.has(iso(d))){ cur++; d.setDate(d.getDate()-1); }
  let best=0, run=0, prev=null; [...days].reverse().forEach(x=>{ const t=new Date(x+'T00:00:00'); run = prev && (t-prev)===864e5 ? run+1 : 1; best=Math.max(best,run); prev=t; });
  return {cur,best,total:days.length};
}
const BADGES=[
 ['⏱️','準時達人','準時完成 10 件以上待辦',`SELECT COUNT(*) n FROM TaskTable t JOIN EnrollTable e ON t.EnrollID_FK=e.EnrollID WHERE e.RecStd_FK=? AND t.CompletionStatus='已完成' AND t.DoneDate<=t.ExpirationDate`,10],
 ['🐦','早鳥','提前 3 天以上完成 3 件',`SELECT COUNT(*) n FROM TaskTable t JOIN EnrollTable e ON t.EnrollID_FK=e.EnrollID WHERE e.RecStd_FK=? AND t.CompletionStatus='已完成' AND julianday(t.ExpirationDate)-julianday(t.DoneDate)>=3`,3],
 ['🎯','專注大師','專注度 5 分的讀書紀錄 3 次',`SELECT COUNT(*) n FROM StudyLogTable l JOIN EnrollTable e ON l.EnrollID_FK=e.EnrollID WHERE e.RecStd_FK=? AND l.FocusScore=5`,3],
 ['🏃','讀書馬拉松','單次讀書 2 小時以上',`SELECT COUNT(*) n FROM StudyLogTable l JOIN EnrollTable e ON l.EnrollID_FK=e.EnrollID WHERE e.RecStd_FK=? AND l.Minutes>=120`,1],
 ['📚','雨露均霑','每一門修課中的課都有讀書紀錄',`SELECT (SELECT COUNT(*) FROM EnrollTable WHERE RecStd_FK=?1 AND EnrollStatus='修課中') - (SELECT COUNT(DISTINCT l.EnrollID_FK) FROM StudyLogTable l JOIN EnrollTable e ON l.EnrollID_FK=e.EnrollID WHERE e.RecStd_FK=?1 AND e.EnrollStatus='修課中') AS miss`,0],
 ['🔥','連續三天','連續 3 天都有讀書紀錄',null,3]
];
function renderRewards(){
  const sid=Number($('#stuG').value);
  const all=q(Q_POINTS).map(r=>({...r,p:r['待辦點數']+r['讀書點數']})).sort((a,b)=>b.p-a.p);
  const me=all.find(r=>r.RecStd===sid); const p=me.p, li=levelOf(p), nxt=LEVELS[li+1];
  $('#ptTotal').textContent=p; $('#ptLevel').textContent=`Lv.${li+1} ${LEVELS[li][1]}・全班第 ${all.indexOf(me)+1} 名`;
  $('#ptBar').style.width = nxt ? Math.round((p-LEVELS[li][0])/(nxt[0]-LEVELS[li][0])*100)+'%' : '100%';
  $('#ptNext').textContent = nxt ? `再 ${nxt[0]-p} 點升到「${nxt[1]}」` : '已經是最高等級';
  $('#ptRule').innerHTML = `<div>準時完成一件待辦 <b>+10</b></div><div>遲交但有完成 <b>+3</b></div><div>每讀 30 分鐘 <b>+1</b></div><div>專注度 5 分 <b>+2</b></div><div class="muted">待辦 ${me['待辦點數']} 點＋讀書 ${me['讀書點數']} 點</div>`;
  const sk=streakOf(sid);
  $('#stk').textContent = sk.cur+' 天'; $('#stkNote').textContent = `最長紀錄 ${sk.best} 天・總共讀書 ${sk.total} 天`;
  $('#badges').innerHTML = BADGES.map(([ic,name,cond,sql,need])=>{
    let ok, prog='';
    if(sql===null){ ok = sk.best>=need; prog=`最長 ${sk.best} 天`; }
    else if(need===0){ const miss=q(sql,[sid])[0].miss; ok = miss<=0; prog = ok?'全部都有':`還有 ${miss} 門沒讀`; }
    else { const n=q(sql,[sid])[0].n; ok=n>=need; prog=`${n} / ${need}`; }
    return `<div class="badge ${ok?'':'lock'}"><div class="ic">${ic}</div><b>${name}</b><small>${cond}</small><small><b>${ok?'已解鎖':'進度 '+prog}</b></small></div>`; }).join('');
  bars('#board', all.slice(0,10).map(r=>({n:(r.RecStd===sid?'▶ ':'')+r.StudentName, v:r.p})), 'n','v',' 點');
  $('#logG').innerHTML = `<span class="h">排行榜用的 SQL（子查詢＋CASE 算點數）</span>${esc(Q_POINTS + '\nORDER BY (待辦點數 + 讀書點數) DESC;')}`;
}
$('#stuG').addEventListener('change', renderRewards);

/* ---------- 月曆＋每週報告 ---------- */
let calY=2026, calM=10; // 0-based month → 11 月
const Q_CAL = `SELECT t.TaskID, t.TaskTitle, t.TaskType, t.CompletionStatus, t.ExpirationDate, c.CourseName
FROM (TaskTable AS t
  INNER JOIN EnrollTable AS e ON t.EnrollID_FK = e.EnrollID)
  INNER JOIN CourseTable AS c ON e.CourseCode_FK = c.CourseCode
WHERE e.RecStd_FK = ?
  AND t.ExpirationDate >= ? AND t.ExpirationDate < ?
  AND (t.TaskTitle LIKE ? OR c.CourseName LIKE ?)
  AND (? = '' OR t.TaskType = ?)
ORDER BY t.ExpirationDate`;
function renderCalendar(){
  const sid=Number($('#stuC').value), kw='%'+$('#calKw').value.trim()+'%', ty=$('#calType').value;
  const first=new Date(calY,calM,1), next=new Date(calY,calM+1,1);
  const iso=x=>x.getFullYear()+'-'+pad(x.getMonth()+1)+'-'+pad(x.getDate());
  const params=[sid, iso(first), iso(next), kw, kw, ty, ty];
  const rows=q(Q_CAL, params);
  const by={}; rows.forEach(r=>{ const k=r.ExpirationDate.slice(0,10); (by[k]=by[k]||[]).push(r); });
  $('#calTitle').textContent = `${calY} 年 ${calM+1} 月・${rows.length} 件待辦`;
  const start=new Date(first); start.setDate(1-first.getDay());
  let html=['日','一','二','三','四','五','六'].map(d=>`<div class="hd">${d}</div>`).join('');
  for(let i=0;i<42;i++){ const d=new Date(start); d.setDate(start.getDate()+i); const k=iso(d);
    if(i>=35 && d.getMonth()!==calM) break;
    const evs=(by[k]||[]).map(r=>{ const cls=r.CompletionStatus==='已完成'?'done':(r.ExpirationDate<NOW?'late':''); return `<div class="ev ${cls}" title="${esc(r.CourseName)}・${esc(r.TaskTitle)}">${esc(r.TaskTitle)}</div>`; }).join('');
    html+=`<div class="d ${d.getMonth()!==calM?'out':''} ${k===NOW.slice(0,10)?'today':''}"><span class="n">${d.getDate()}</span>${evs}</div>`; }
  $('#cal').innerHTML=html;
  showSQL('#logC', Q_CAL, params);
  // 每週報告
  const wk=(a,b)=>q(`SELECT
    (SELECT ROUND(COALESCE(SUM(l.Minutes),0)/60.0,1) FROM StudyLogTable l JOIN EnrollTable e ON l.EnrollID_FK=e.EnrollID WHERE e.RecStd_FK=?1 AND l.StudyDate>=datetime(NOW(),?2) AND l.StudyDate<datetime(NOW(),?3)) AS h,
    (SELECT COUNT(*) FROM TaskTable t JOIN EnrollTable e ON t.EnrollID_FK=e.EnrollID WHERE e.RecStd_FK=?1 AND t.CompletionStatus='已完成' AND t.DoneDate>=datetime(NOW(),?2) AND t.DoneDate<datetime(NOW(),?3)) AS n,
    (SELECT COUNT(*) FROM TaskTable t JOIN EnrollTable e ON t.EnrollID_FK=e.EnrollID WHERE e.RecStd_FK=?1 AND t.CompletionStatus='已完成' AND t.DoneDate<=t.ExpirationDate AND t.DoneDate>=datetime(NOW(),?2) AND t.DoneDate<datetime(NOW(),?3)) AS ok`,[sid,a,b])[0];
  const w1=wk('-7 days','+0 days'), w0=wk('-14 days','-7 days');
  const rate=w=>w.n?Math.round(w.ok/w.n*100):0;
  const cell=(label,v,pv,unit)=>{ const d=Math.round((v-pv)*10)/10; return `<div class="badge"><small>${label}</small><b style="font-size:26px;font-family:var(--display)">${v}${unit}</b><span class="delta ${d>=0?'up':'down'}">${d>=0?'▲':'▼'} ${Math.abs(d)}${unit}（上週 ${pv}${unit}）</span></div>`; };
  $('#weekRpt').innerHTML = cell('讀書時數',w1.h,w0.h,' 小時')+cell('完成件數',w1.n,w0.n,' 件')+cell('準時率',rate(w1),rate(w0),'%');
}
['#stuC','#calType'].forEach(s=>$(s).addEventListener('change',renderCalendar));
$('#calKw').addEventListener('input',renderCalendar);
$('#calPrev').addEventListener('click',()=>{ calM--; if(calM<0){calM=11;calY--;} renderCalendar(); });
$('#calNext').addEventListener('click',()=>{ calM++; if(calM>11){calM=0;calY++;} renderCalendar(); });

/* ---------- 資料表卡片 ---------- */
function renderSchema(){
  $('#tcards').innerHTML = Object.entries(DATA).map(([t,{cols}])=>{
    const n = q(`SELECT COUNT(*) n FROM ${t}`)[0].n;
    return `<div class="tcard"><h4>${t}<span>${META[t][0]}・${n} 筆</span></h4><ul>${cols.map((c,i)=>`<li>${i===0?'<em>PK</em>':/_FK$/.test(c)?'<em>FK</em>':''}${c}</li>`).join('')}</ul></div>`;
  }).join('');
}

/* ---------- 導覽 ---------- */
const VIEWS = ['home','tasks','study','remind','rewards','calendar','insights','sql','schema'];
function go(v){ if(!VIEWS.includes(v)) v='home';
  if(window.studyTrackSession&&!window.studyTrackSession.authenticated&&v!=='home'){openAccount();return;}
  document.querySelectorAll('section[data-view]').forEach(s=>s.hidden = s.dataset.view!==v);
  document.querySelectorAll('#nav a').forEach(a=>a.toggleAttribute('aria-current', a.getAttribute('href')==='#'+v) || a.setAttribute('aria-current','page'));
  document.querySelectorAll('#nav a').forEach(a=>{ if(a.getAttribute('href')==='#'+v) a.setAttribute('aria-current','page'); else a.removeAttribute('aria-current'); });
  try{ history.replaceState(null,'','#'+v); }catch(e){}
  const sec=document.querySelector('section[data-view="'+v+'"]');
  sec.querySelectorAll('.card,.note,.stat,.tcard,.sqllog,.presets,h2,.lead,.eyebrow,.controls').forEach((el,k)=>{el.classList.remove('reveal');void el.offsetWidth;el.style.setProperty('--i',k);el.classList.add('reveal');});
  sec.querySelectorAll('.bar .fl,.meter i').forEach((el,k)=>{el.style.animation='none';void el.offsetWidth;el.style.animation='';el.style.setProperty('--i',k);});
  window.scrollTo({top:0});
}
document.addEventListener('pointermove',e=>{const c=e.target.closest&&e.target.closest('.card,.note');if(!c)return;const r=c.getBoundingClientRect();c.style.setProperty('--mx',(e.clientX-r.left)+'px');c.style.setProperty('--my',(e.clientY-r.top)+'px');});
document.querySelectorAll('#nav a').forEach(a=>a.addEventListener('click', e=>{ e.preventDefault(); go(a.getAttribute('href').slice(1)); }));
function renderAll(){ renderHome(); renderTasks(); renderStudy(); renderRemind(); renderRewards(); renderCalendar(); renderInsights(); renderSchema(); }
function resetDB(){ location.reload(); }

fetch('/api/session').then(r=>{if(!r.ok)throw new Error('雲端 API 連線失敗');return r.json();}).then(s=>{
  csrf=s.csrf; window.studyTrackSession=s; accountReady(s);
  if(!s.authenticated){
    $('#homeDue').textContent='登入後查看自己的待辦與學習紀錄。';
    $('#loading').hidden=true;go('home');openAccount();return;
  }
  fillStudents(); $('#tmLen').dispatchEvent(new Event('change'));
  const busy = q(`SELECT e.RecStd_FK s, COUNT(*) n FROM TaskTable t JOIN EnrollTable e ON t.EnrollID_FK=e.EnrollID WHERE t.CompletionStatus<>'已完成' AND t.ExpirationDate BETWEEN NOW() AND datetime(NOW(),'+3 days') GROUP BY e.RecStd_FK ORDER BY n DESC LIMIT 1`)[0];
  if(busy){ ['#stuR','#stuC','#stuG'].forEach(s=>$(s).value=String(busy.s)); }
  $('#presets').innerHTML = PRESETS.map((p,i)=>`<button type="button" data-original-action="setPreset(${i})">${p[0]}</button>`).join('');
  renderAll(); setPreset(0);
  $('#loading').hidden = true; go((location.hash||'#home').slice(1));
}).catch(err=>{ $('#loading').innerHTML = '<span class="err">資料庫載入失敗：'+esc(err.message)+'。請重新整理頁面。</span>'; });

document.addEventListener('click',e=>{const b=e.target.closest('[data-original-action]');if(!b)return;const a=b.dataset.originalAction;if(a==="go('tasks')")go('tasks');else if(a==="go('sql')")go('sql');else if(a==='resetDB()')resetDB();else{const n=/^setPreset\((\d+)\)$/.exec(a);if(n)setPreset(Number(n[1]));}});
window.addEventListener('error',e=>{if(e.error)toast(e.error.message);});
