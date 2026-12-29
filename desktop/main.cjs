'use strict'
const {app, BrowserWindow, dialog, Menu, session, shell} = require('electron')
const fs = require('node:fs')
const path = require('node:path')
const readline = require('node:readline')

app.setName('WOOD')
const iconFile = ['wood.ico', '../frontend/dist/wood.ico', '../frontend/dist/wood-512.png']
  .map(name=>path.join(__dirname, name)).find(name=>fs.existsSync(name))

app.setPath('userData', process.env.WOOD_PROFILE)
app.setAppUserModelId('WOOD.PersonalAssistant')
app.enableSandbox()
app.commandLine.appendSwitch('disable-background-networking')
app.commandLine.appendSwitch('no-proxy-server')
let win
let started = false
const channel = require('node:net').connect(Number(process.env.WOOD_CHANNEL),'127.0.0.1')
channel.write(process.env.WOOD_NONCE+'\n')
delete process.env.WOOD_NONCE
delete process.env.WOOD_CHANNEL
channel.on('error', ()=>app.exit(1))
const input = readline.createInterface({input:channel})
input.on('close', () => app.quit())
app.on('window-all-closed', () => app.quit())

async function start(url) {
  const {origin, hostname, pathname, protocol} = new URL(url)
  if (protocol!=='http:' || hostname!=='127.0.0.1' || !/^\/start\/[\w-]{43}$/.test(pathname))
    throw Error('Invalid local address')
  await app.whenReady()
  Menu.setApplicationMenu(null)
  const local = session.defaultSession
  const allowed = url => url.startsWith(origin+'/') || url.startsWith('blob:'+origin+'/') || url.startsWith('data:')
  local.webRequest.onBeforeRequest((details, done) => done({cancel:!allowed(details.url)}))
  local.setPermissionCheckHandler((contents, permission) =>
    contents===win?.webContents && permission==='notifications' && contents.getURL()===origin+'/')
  local.setPermissionRequestHandler((contents, permission, done) =>
    done(contents===win?.webContents && permission==='notifications' && contents.getURL()===origin+'/'))
  local.on('will-download', (event, item) => {
    if (!item.getURL().startsWith('blob:'+origin+'/')) event.preventDefault()
  })
  win = new BrowserWindow({
    title:'WOOD', width:1200, height:820, minWidth:720, minHeight:580, show:false,
    icon:iconFile,
    backgroundColor:'#19182d', titleBarStyle:'hidden',
    titleBarOverlay:{color:'#19182d00',symbolColor:'#fff5e8',height:38},
    webPreferences:{nodeIntegration:false, contextIsolation:true, sandbox:true, devTools:false,
      spellcheck:false, webviewTag:false, backgroundThrottling:false, preload:path.join(__dirname,'preload.cjs')},
  })
  const page = win.webContents
  page.setWindowOpenHandler(({url})=>{
    const dest=URL.parse(url)
    if (dest?.protocol==='https:' && !dest.username && !dest.password && !dest.port &&
        /^(?:[a-z0-9-]+\.)+[a-z]{2,}$/i.test(dest.hostname) && page.getURL()===origin+'/') {
      dialog.showMessageBox(win,{type:'question',title:'WOOD · External link',
        message:`Open ${dest.hostname} in your default browser?`,detail:dest.href,
        buttons:['Cancel','Open in browser'],defaultId:0,cancelId:0
      }).then(({response})=>{if(response===1)return shell.openExternal(dest.href)}).catch(()=>{})
    }
    return {action:'deny'}
  })
  page.on('will-navigate', event=>event.preventDefault())
  page.on('will-attach-webview', event=>event.preventDefault())
  win.on('page-title-updated', event=>event.preventDefault())
  if(iconFile){try{win.setIcon(iconFile)}catch{}}
  page.on('render-process-gone', ()=>app.exit(1))
  win.once('ready-to-show', ()=>win.show())
  win.on('closed', ()=>{win=null})
  await win.loadURL(url)
}

input.on('line', async line => {
  try {
    const msg=JSON.parse(line)
    if (msg.type==='start' && !started) {
      started=true
      await start(msg.url)
    } else if (msg.type==='show' && win) {
      if (win.isMinimized()) win.restore()
      win.show()
      win.focus()
      if (msg.panel) win.webContents.send('wood-panel', msg.panel)
    } else if (msg.type==='folder') {
      const result = win && await dialog.showOpenDialog(win, {
        title:'WOOD · Choose a project folder', properties:['openDirectory','dontAddToRecent'],
      }).catch(()=>null)
      channel.write(JSON.stringify(result?.filePaths[0]??null)+'\n')
    }
  } catch {
    app.exit(1)
  }
})
