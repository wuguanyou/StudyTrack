'use strict';
// This area reads a separate admin endpoint and never replaces S.me or S.tasks.
let historyData=null, historyPage=1;
function historyTable(rows,columns){return rows.length?`<table><thead><tr>${columns.map(([,label])=>`<th>${esc(label)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${columns.map(([key])=>`<td>${esc(r[key])}</td>`).join('')}</tr>`).join('')}</tbody></table>`:empty('沒有符合的歷史資料。');}
function historyRows(kind,sid){const a=historyData[kind];return sid?a.filter(r=>(r.RecStd??r.RecStd_FK)===sid):a;}
function renderHistory(){
 if(!historyData)return;
 const sid=Number($('#historyStudent').value),students=sid?historyData.students.filter(s=>s.RecStd===sid):historyData.students;
 const enroll=historyRows('enrollments',sid),tasks=historyRows('tasks',sid),logs=historyRows('logs',sid);
 const names=new Map(historyData.students.map(s=>[s.RecStd,s.StudentName]));
 $('#historyStats').innerHTML=stat(students.length,'原有學生')+stat(enroll.length,'歷史修課')+stat(tasks.length,'歷史待辦')+stat(logs.length,'歷史讀書紀錄');
 const methods=[...new Set(logs.map(l=>l.StudyMethod))];
 $('#historyFocus').innerHTML=bars(methods.map(n=>{const a=logs.filter(l=>l.StudyMethod===n&&l.FocusScore!=null);return {n,v:a.length?Math.round(a.reduce((s,l)=>s+l.FocusScore,0)/a.length*100)/100:0};}),5);
 const courseIDs=[...new Set(enroll.map(e=>e.CourseCode_FK))];
 $('#historyLate').innerHTML=bars(courseIDs.map(code=>{const es=enroll.filter(e=>e.CourseCode_FK===code),ids=new Set(es.map(e=>e.EnrollID)),done=tasks.filter(t=>ids.has(t.EnrollID_FK)&&t.CompletionStatus==='已完成');const rate=done.length?Math.round(done.filter(t=>t.DoneDate&&instant(t.DoneDate)>instant(t.ExpirationDate)).length/done.length*100):0;return {n:es[0].CourseName,v:rate,label:rate+'%',count:done.length};}).filter(r=>r.count>=5).sort((a,b)=>b.v-a.v).slice(0,10),100);
 const board=students.map(s=>{const points=logs.filter(l=>l.RecStd===s.RecStd).reduce((n,l)=>n+Math.floor(l.Minutes/30)+(l.FocusScore===5?2:0),0)+tasks.filter(t=>t.RecStd===s.RecStd&&t.CompletionStatus==='已完成').reduce((n,t)=>n+(t.DoneDate&&instant(t.DoneDate)<=instant(t.ExpirationDate)?10:3),0);return {n:s.StudentName,v:points};}).sort((a,b)=>b.v-a.v);
 $('#historyBoard').innerHTML=bars(board);
 const today=localdate().slice(0,10),start=shiftKey(today,-6);
 $('#historyGoals').innerHTML=bars(students.map(s=>{const minutes=logs.filter(l=>l.RecStd===s.RecStd&&l.StudyDate.slice(0,10)>=start&&instant(l.StudyDate)<=new Date()).reduce((n,l)=>n+l.Minutes,0);const percent=Math.round(minutes/(60*s.ReadingGoals)*100);return {n:s.StudentName,v:percent,label:percent+'%'};}),100);
 const kind=$('#historyKind').value,q=$('#historyQuery').value.trim().toLowerCase();
 let list=historyRows(kind,sid).map(r=>({...r,StudentName:names.get(r.RecStd??r.RecStd_FK),StudyDate:fmt(r.StudyDate),ExpirationDate:fmt(r.ExpirationDate),DoneDate:fmt(r.DoneDate),StudyHours:(logs.filter(l=>l.EnrollID_FK===r.EnrollID).reduce((n,l)=>n+l.Minutes,0)/60).toFixed(1)}));
 list=list.filter(r=>Object.values(r).some(v=>String(v??'').toLowerCase().includes(q)));
 const columns=kind==='tasks'?[['StudentName','學生'],['CourseName','課程'],['TaskTitle','待辦'],['TaskType','類型'],['ExpirationDate','截止'],['CompletionStatus','狀態'],['DoneDate','完成時間'],['EstHours','預估小時'],['Content','內容']]:kind==='logs'?[['StudentName','學生'],['CourseName','課程'],['StudyDate','讀書時間'],['Minutes','分鐘'],['StudyMethod','方式'],['FocusScore','專注度'],['ReadingContent','讀書內容'],['Reflections','心得']]:[['StudentName','學生'],['CourseName','課程'],['CourseNumber','課號'],['Teacher','教師'],['EnrollStatus','修課狀態'],['TargetScore','目標分數'],['StudyHours','累計讀書小時']];
 const pages=Math.max(1,Math.ceil(list.length/30));historyPage=Math.max(1,Math.min(pages,historyPage));
 $('#historyResults').innerHTML=historyTable(list.slice((historyPage-1)*30,historyPage*30),columns);
 $('#historyPage').textContent=`第 ${historyPage} / ${pages} 頁，共 ${list.length} 筆`;
 $('#historyPrev').disabled=historyPage===1;$('#historyNext').disabled=historyPage===pages;
 const comparisons=tasks.filter(t=>t.EstHours!=null&&logs.some(l=>l.TaskID_FK===t.TaskID)).map(t=>{const actual=logs.filter(l=>l.TaskID_FK===t.TaskID).reduce((n,l)=>n+l.Minutes,0)/60;return {TaskTitle:t.TaskTitle,EstHours:t.EstHours,ActualHours:actual.toFixed(1),Difference:(actual-t.EstHours).toFixed(1)};}).sort((a,b)=>Number(b.Difference)-Number(a.Difference));
 $('#historyEstimate').innerHTML=historyTable(comparisons.slice(0,30),[['TaskTitle','待辦'],['EstHours','預估小時'],['ActualHours','實際小時'],['Difference','差距']]);
 $('#historySQL').textContent=historyData.sql.join(';\n\n')+';';
}
async function loadHistory(){
 if(!S.me?.CanViewHistory)return;
 const btn=$('#openHistory');btn.disabled=true;
 try{historyData=await api('admin/history');$('#historyStudent').innerHTML='<option value="">全班總覽</option>'+historyData.students.map(s=>`<option value="${s.RecStd}">${esc(s.StudentName)} · ${esc(s.StudentID)}</option>`).join('');historyPage=1;$('#adminHistory').hidden=false;go('home');renderHistory();$('#adminHistory').scrollIntoView({behavior:'smooth',block:'start'});}finally{btn.disabled=false;}
}
$('#openHistory').onclick=safe(loadHistory);
for(const id of ['historyStudent','historyKind'])$('#'+id).onchange=()=>{historyPage=1;renderHistory();};
$('#historyQuery').oninput=()=>{historyPage=1;renderHistory();};
$('#historyPrev').onclick=()=>{historyPage--;renderHistory();};$('#historyNext').onclick=()=>{historyPage++;renderHistory();};
function clearHistory(){historyData=null;$('#adminHistory').hidden=true;$('#openHistory').hidden=true;for(const id of ['historyStudent','historyStats','historyResults','historyFocus','historyLate','historyBoard','historyGoals','historyEstimate','historySQL'])$('#'+id).replaceChildren();$('#historyQuery').value='';}
$('#historyClose').onclick=()=>{$('#adminHistory').hidden=true;};
