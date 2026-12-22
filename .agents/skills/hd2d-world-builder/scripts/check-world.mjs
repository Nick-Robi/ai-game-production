import fs from 'node:fs'
import path from 'node:path'
import {prepare, check} from './world.mjs'
import {pathToFileURL} from 'node:url'
export function load(worldFile,routeFile) {
  if(!worldFile)throw Error('Expected world.json [routes.json]')
  const read=f=>JSON.parse(fs.readFileSync(f,'utf8').replace(/^\uFEFF/,''))
  const raw=read(worldFile), w=prepare(raw)
  const sibling=path.join(path.dirname(worldFile),'routes.json')
  const routes=routeFile?read(routeFile):fs.existsSync(sibling)?read(sibling):[]
  const report=check(w,routes)
  if(!report.passedSegments)console.warn('No positive route tested. Only spots and any negative tests were checked.')
  return {raw,w,routes,report}
}
if(import.meta.url===pathToFileURL(process.argv[1]).href){
  try{console.log(load(...process.argv.slice(2)).report)}
  catch(e){console.error(e.message); process.exitCode=1}
}
