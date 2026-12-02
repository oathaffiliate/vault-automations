// Build class-map.json: gradebook column id -> {class, points}.
// Run this in the DevTools console of your browser on https://<your-blackboard-host>/learn/api/v1/users/me.
// You must be logged in to Blackboard. Fetch fails on Ultra pages, so use the page above.
// Set TERM to the course-id prefix of your term. The class label is the next two parts of the course id
// (for example, FA26_CS_101_01 gives "CS 101").
// At the end, run copy(JSON.stringify(window.__map, null, 1)) and paste the result into blackboard/class-map.json.
const TERM = 'FA26_';  // Example. Use the prefix that your school puts on the course ids of this term.
const H = {credentials: 'include', headers: {Accept: 'application/json, text/plain, */*'}};  // Without Accept, the server returns a 404.
const g = u => fetch(u, H).then(r => r.json());
const me = JSON.parse(document.body.innerText);
const ms = await g(`/learn/api/v1/users/${me.id}/memberships?expand=course&limit=100`);
const map = {};
for (const m of ms.results.filter(m => (m.course?.courseId || '').startsWith(TERM))) {
  const label = m.course.courseId.slice(TERM.length).split('_').slice(0, 2).join(' ');
  const cols = (await g(`/learn/api/v1/courses/${m.course.id}/gradebook/columns?limit=300`)).results || [];
  for (const c of cols) {
    const id = (c.id.match(/_(\d+)_1/) || [])[1];  // The calendar feed uses this id in its event UID.
    if (id) map[id] = {class: label, points: c.possible || 0};
  }
}
window.__map = map;
Object.keys(map).length  // The number of items found.
