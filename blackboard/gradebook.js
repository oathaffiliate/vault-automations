// Run in your browser on https://<your-blackboard-host>/learn/api/v1/users/me (fetch fails from Ultra pages).
// Returns {sub, zero}: sub = "CLASS · name" with a submission (due in the last 21 days or later),
// zero = graded 0 with no submission (missing work), with points and due date. Set TERM to your term's course-id prefix.
const H={credentials:'include',headers:{Accept:'application/json, text/plain, */*'}}, g=u=>fetch(u,H).then(r=>r.json());
const me=JSON.parse(document.body.innerText), ms=await g(`/learn/api/v1/users/${me.id}/memberships?expand=course&limit=100`);
const TERM='FA26_';  // example: the prefix your school puts on this term's course ids
const since=Date.now()-21*864e5, sub=[], zero=[];
for(const m of ms.results.filter(m=>(m.course?.courseId||'').startsWith(TERM))){
  const lbl=m.course.courseId.replace(TERM,'').split('_').slice(0,2).join(' ');
  const cols=(await g(`/learn/api/v1/courses/${m.course.id}/gradebook/columns?limit=300`)).results||[];
  const by=Object.fromEntries(((await g(`/learn/api/v1/courses/${m.course.id}/gradebook/grades?userId=${me.id}&limit=300`)).results||[]).map(x=>[x.columnId,x]));
  for(const c of cols){ const n=(c.columnName||'').trim(), x=by[c.id]; if(!x||!n) continue;
    if((x.lastAttemptId||x.status==='NEEDS_GRADING') && (!c.dueDate||Date.parse(c.dueDate)>since)) sub.push(`${lbl} · ${n}`);
    else if(x.status==='GRADED'&&!x.lastAttemptId&&x.effectiveScore===0&&!/^Professionalism/.test(n)) zero.push(`${lbl} · ${n} | ${c.possible} pts | due ${(c.dueDate||'').slice(0,10)}`);}
}
window.__gb={sub,zero}; JSON.stringify({sub:sub.length, zero})  // output truncates near 1,000 chars: read window.__gb.sub.slice(0,30), then .slice(30), ...
