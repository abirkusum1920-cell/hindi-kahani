// HINDI KAHANI ঘড়ি — প্রতি ১০ মিনিটে দেখে; রোজ বিকেল ৪টা আর সন্ধ্যা ৭টায় GitHub-কে ভিডিও বানাতে বলে।
const REPO = 'abirkusum1920-cell/hindi-kahani';
const JOBS = [
  {key: 'v16', wf: 'make-video.yml', at: 16, inputs: {trigger: 'auto'}},
  {key: 'v19', wf: 'make-video.yml', at: 19, inputs: {trigger: 'auto'}},
];

function tick() {
  const p = PropertiesService.getScriptProperties();
  const now = new Date();
  const ymd = Utilities.formatDate(now, 'Asia/Kolkata', 'yyyy-MM-dd');
  const h = Number(Utilities.formatDate(now, 'Asia/Kolkata', 'H'));
  JOBS.forEach(function (j) {
    if (!(h >= j.at && h < j.at + 2)) return;
    const k = 'done_' + j.key;
    if (p.getProperty(k) === ymd) return;
    if (run_(j.wf, j.inputs)) p.setProperty(k, ymd);
  });
}

function run_(wf, inputs) {
  const p = PropertiesService.getScriptProperties();
  const r = UrlFetchApp.fetch('https://api.github.com/repos/' + REPO + '/actions/workflows/' + wf + '/dispatches', {
    method: 'post', contentType: 'application/json', muteHttpExceptions: true,
    headers: {Authorization: 'Bearer ' + p.getProperty('GH_TOKEN'), Accept: 'application/vnd.github+json'},
    payload: JSON.stringify({ref: 'main', inputs: inputs || {}})});
  const ok = r.getResponseCode() === 204;
  if (!ok) {
    MailApp.sendEmail(Session.getEffectiveUser().getEmail(), '⚠️ HINDI KAHANI ঘড়ি: GitHub কাজ চালাতে পারেনি',
      wf + ' চালানো যায়নি (' + r.getResponseCode() + '): ' + r.getContentText().slice(0, 200));
  }
  return ok;
}

function setup() {
  ScriptApp.getProjectTriggers().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger('tick').timeBased().everyMinutes(10).create();
  Logger.log('✅ ঘড়ি চালু — প্রতি ১০ মিনিটে দেখবে');
}
