const assert=require('node:assert/strict')
const vm=require('node:vm')
const src=require('node:fs').readFileSync(__dirname+'/app.js','utf8')
const ctx={}
vm.runInNewContext(src.slice(src.indexOf('function measuredHeat'),src.indexOf('function grillNotice')),ctx)
const grill={status:'Connected',t:600,rows:[{n:5,v:230},{n:6,v:215},{n:7,v:235},{n:8,v:400}]}
const heat=ctx.measuredHeat(grill,600)
assert.equal(heat.temp,225)
assert.equal(ctx.measuredHeat({...grill,status:'Off or cooling'},600),null)
assert.equal(ctx.measuredHeat(grill,691),null)
assert.equal(ctx.measuredHeat({...grill,rows:[{n:8,v:400}]},600),null)
assert.equal(ctx.measuredHeat({...grill,rows:[{n:5,v:230},{n:6,v:601}]},600).temp,230)
assert.equal(ctx.measuredHeat({...grill,rows:[{n:5,v:230},{n:6,v:211}]},600).temp,211)
console.log('Live sensor availability tests passed')
