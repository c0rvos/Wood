'use strict'
const {ipcRenderer} = require('electron')
window.addEventListener('DOMContentLoaded',()=>{
  document.documentElement.dataset.shell='electron'
},{once:true})
// This channel only receives panel names. No Node or IPC methods cross into React.
ipcRenderer.on('wood-panel', (_, name) => {
  if (typeof name === 'string') window.dispatchEvent(new CustomEvent('wood-panel',{detail:name}))
})
