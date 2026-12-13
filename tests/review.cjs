// Exercise the generated offline page without requiring a browser or network.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const html = fs.readFileSync(process.argv[2], 'utf8');
const lang = html.match(/<html lang="([^"]+)"/)[1];
const elements = {};
function node(){
  return {children:[], value:'', append(...args){this.children.push(...args)},
    select(){}, setAttribute(){}, pause(){}, focus(){}};
}
const document = {
  documentElement:{lang}, getElementById(id){return elements[id]??=node()},
  createElement:node, execCommand:()=>false
};
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],
  {document,localStorage:{},confirm:()=>true});
const {film,stamp,notes,changes,approve,result,ver}=elements;
film.currentTime=1.5;
stamp.onclick();
notes.value+='留半秒';
const note=notes.value;
assert.match(note,/00:00:01.5 留半秒/);
const code=ver.textContent.split(' / ')[1];
for(const language of [lang,lang==='zh-CN'?'en-US':'zh-CN']){
  assert.equal(document.documentElement.lang,language);
  assert.equal(film.currentTime,1.5);
  assert.equal(notes.value,note);
  changes.onclick();
  assert.ok(result.value.includes(note));
  approve.onclick();
  assert.ok(result.value.includes(code));
  assert.ok(result.value.includes(language==='zh-CN'?'请导入剪映':'install the draft'));
  elements.lang.onclick();
}
