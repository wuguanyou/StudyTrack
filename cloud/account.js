/* One optional login entrance; original nine-page layout remains intact. */
let accountState;
const accountEl=id=>document.getElementById(id);
function accountReady(state){
  accountState=state;
  accountEl('accountOpen').textContent=state.authenticated?'我的帳號':'登入';
  accountEl('accountGuest').hidden=state.authenticated;
  accountEl('accountMember').hidden=!state.authenticated;
  accountEl('googleLogin').hidden=!state.google_login;
  accountEl('accountIdentity').textContent=state.authenticated?state.user.StudentName+' · '+state.user.Email:'登入後查看和管理自己的課程、待辦與讀書紀錄。';
  accountEl('googleLink').hidden=!state.authenticated||!state.google_login||!!state.user?.GoogleSub;
  if(state.authenticated&&sessionStorage.getItem('studytrack-welcome')){sessionStorage.removeItem('studytrack-welcome');openAccount();}
  const code=new URLSearchParams(location.search).get('auth_error');
  if(code){accountEl('accountMessage').textContent=code==='email_exists'?'這個 Email 已有密碼帳號，請先用密碼登入，再點「連結 Google 登入」。':'Google 登入或日曆授權未完成，請重試。';openAccount();}
}
async function accountAPI(path,method='GET',data,extraHeaders={}){
  const r=await fetch(path,{method,headers:{'Content-Type':'application/json','X-CSRF-Token':accountState.csrf,...extraHeaders},body:data===undefined?undefined:JSON.stringify(data)});
  const result=await r.json();if(!r.ok)throw new Error(result.error||'操作失敗');return result;
}
const accountEscape=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const accountGuard=fn=>async e=>{try{accountEl('accountMessage').textContent='';await fn(e);}catch(err){accountEl('accountMessage').textContent=err.message;}};
async function openAccount(){
  if(!accountEl('accountDialog').open)accountEl('accountDialog').showModal();
  if(accountState?.authenticated){
    await loadEnrollments();await loadCalendar();
  }
}
async function loadEnrollments(){
  const data=await accountAPI('/api/enrollments');
  accountEl('enrollmentList').textContent=data.rows.filter(r=>r.EnrollStatus==='修課中').map(r=>r.CourseName).join('、')||'尚未修課，請先搜尋並加選一門課，再使用原本的待辦與讀書表單。';
}
let coursePickerTarget=null;
async function searchAccountCourses(){
  const data=await accountAPI('/api/courses?q='+encodeURIComponent(accountEl('courseKeyword').value));
  accountEl('accountCourses').innerHTML=data.rows.map(r=>`<div class="account-row"><span>${accountEscape(r.CourseName)} · ${accountEscape(r.Teacher)}</span><button type="button" class="ghost" data-enroll="${r.CourseCode}">加選</button></div>`).join('')||'查無課程，請更換課名或教師關鍵字。';
}
async function openCoursePicker(target){
  coursePickerTarget=target;await openAccount();
  accountEl('courseSearchForm').closest('details').open=true;
  await searchAccountCourses();accountEl('courseKeyword').focus();
}
document.addEventListener('click',accountGuard(async e=>{
  const button=e.target.closest('[data-course-picker]');
  if(button)await openCoursePicker(button.dataset.coursePicker);
}));
async function loadCalendar(){
  const data=await accountAPI('/api/calendar/status');
  const status=data.connection;
  accountEl('calendarAuthorize').hidden=!accountState.calendar_enabled;
  accountEl('calendarDisconnect').hidden=!status;
  accountEl('calendarRetry').hidden=!status;
  accountEl('calendarStatus').textContent=status?`日曆：${status.Status}。待同步 ${data.pending} 筆；錯誤 ${data.errors} 筆。${status.LastError||''}`:'Google 日曆尚未授權，不影響其他功能。授權後，待辦會設定截止前 24 小時提醒。';
}
accountEl('accountOpen').addEventListener('click',accountGuard(openAccount));
accountEl('accountClose').addEventListener('click',()=>accountEl('accountDialog').close());
let registering=false;
accountEl('registerToggle').addEventListener('click',()=>{
  registering=!registering;accountEl('registerNameLabel').hidden=!registering;accountEl('registerName').required=registering;
  accountEl('accountSubmit').textContent=registering?'建立帳號':'登入';accountEl('registerToggle').textContent=registering?'改為登入':'建立帳號';
  accountEl('accountPassword').autocomplete=registering?'new-password':'current-password';
});
accountEl('loginForm').addEventListener('submit',accountGuard(async e=>{
  e.preventDefault();const button=accountEl('accountSubmit');button.disabled=true;
  try{
    await accountAPI('/api/auth/'+(registering?'register':'login'),'POST',{email:accountEl('accountEmail').value,password:accountEl('accountPassword').value,...(registering?{name:accountEl('registerName').value}:{})});
    if(registering)sessionStorage.setItem('studytrack-welcome','1');location.reload();
  }finally{button.disabled=false;}
}));
accountEl('logoutButton').addEventListener('click',accountGuard(async()=>{await accountAPI('/api/auth/logout','POST',{});location.reload();}));
accountEl('courseSearchForm').addEventListener('submit',accountGuard(async e=>{
  e.preventDefault();await searchAccountCourses();
}));
accountEl('accountDialog').addEventListener('click',accountGuard(async e=>{
  const button=e.target.closest('[data-enroll],[data-edit],[data-delete]');if(!button)return;button.disabled=true;
  try{
    if(button.dataset.enroll){
      const code=Number(button.dataset.enroll);
      const enrolled=await accountAPI('/api/enrollments','POST',{CourseCode:code});
      await loadEnrollments();renderAll();button.textContent='已加選';toast('已加選課程，課程選單已更新');
      if(coursePickerTarget){
        const target=accountEl(coursePickerTarget),row=enrolled.rows.find(r=>r.CourseCode===code);
        if(row)target.value=String(row.EnrollID);
        accountEl('accountDialog').close();target.focus();coursePickerTarget=null;
      }
    }
    else if(button.dataset.edit){await editPersonal(button.dataset.kind,Number(button.dataset.edit));}
    else if(button.dataset.delete){if(!confirm('確定刪除這筆自己的資料？對應日曆事件也會刪除。'))return;await accountAPI('/api/'+button.dataset.kind+'/'+button.dataset.delete,'DELETE',undefined,{'If-Match':button.dataset.version});await loadPersonal();renderAll();}
  }finally{button.disabled=false;}
}));
accountEl('calendarRetry').addEventListener('click',accountGuard(async()=>{await accountAPI('/api/calendar/retry','POST',{});await loadCalendar();}));
accountEl('calendarDisconnect').addEventListener('click',accountGuard(async()=>{await accountAPI('/api/calendar/disconnect','POST',{});await loadCalendar();}));
async function loadPersonal(){
  const kind=accountEl('personalType').value;const data=await accountAPI('/api/'+kind);
  accountEl('personalRows').innerHTML=data.rows.map(r=>{const id=kind==='tasks'?r.TaskID:r.LogID;return `<div class="account-row"><span>${accountEscape(kind==='tasks'?r.TaskTitle:r.StudyDate+' · '+r.Minutes+' 分鐘')}</span><button type="button" class="ghost" data-kind="${kind}" data-edit="${id}">編輯</button><button type="button" class="ghost" data-kind="${kind}" data-delete="${id}" data-version="${r.RowVersion}">刪除</button></div>`;}).join('')||'目前沒有資料';
}
accountEl('personalLoad').addEventListener('click',accountGuard(loadPersonal));
accountEl('personalType').addEventListener('change',accountGuard(loadPersonal));
let editing;
async function editPersonal(kind,id){
  const row=await accountAPI('/api/'+kind+'/'+id);editing={kind,id,version:row.RowVersion};
  accountEl('personalEditor').hidden=false;accountEl('taskFields').hidden=kind!=='tasks';accountEl('logFields').hidden=kind!=='logs';
  if(kind==='tasks'){accountEl('editTitle').value=row.TaskTitle;accountEl('editDue').value=row.ExpirationDate.slice(0,16).replace(' ','T');}
  else{accountEl('editMinutes').value=row.Minutes;accountEl('editFocus').value=row.FocusScore??'';accountEl('editMethod').value=row.StudyMethod;}
}
accountEl('personalEditor').addEventListener('submit',accountGuard(async e=>{
  e.preventDefault();const body=editing.kind==='tasks'?{TaskTitle:accountEl('editTitle').value,ExpirationDate:accountEl('editDue').value}:{Minutes:Number(accountEl('editMinutes').value),FocusScore:accountEl('editFocus').value===''?null:Number(accountEl('editFocus').value),StudyMethod:accountEl('editMethod').value};
  await accountAPI('/api/'+editing.kind+'/'+editing.id,'PATCH',body,{'If-Match':String(editing.version)});accountEl('personalEditor').hidden=true;await loadPersonal();renderAll();
}));
