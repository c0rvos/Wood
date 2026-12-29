export function Pine() {
  return <svg width="36" height="36" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" shapeRendering="crispEdges">
    <path d="M11 1h2v3h2v3h2v2h-2v2h3v2h2v2h-4v1h2v2h3v2h-8v3h-2v-3H3v-2h3v-2h2v-1H4v-2h2v-2h3V9H7V7h2V4h2z"/>
    <path fill="#ffdc96" d="M19 2h1v2h2v1h-2v2h-1V5h-2V4h2z"/>
  </svg>
}

const sprites = {
  today: <>
    <path fill="#ff956f" d="M2 3h12v10H2z"/>
    <path fill="#ffeec7" d="M2 6h12v7H2zM3 13h10v1H3z"/>
    <path fill="#946281" d="M4 1h2v4H4zM10 1h2v4h-2z"/>
    <path fill="#e16863" d="M4 7h2v2H4zM7 7h2v2H7zM10 7h2v2h-2zM4 10h2v2H4zM7 10h2v2H7z"/>
  </>,
  tasks: <>
    <path fill="#82c987" d="M2 3h12v11H2zM3 2h10v13H3z"/>
    <path fill="#c5ee9d" d="M3 3h10v10H3z"/>
    <path fill="#65946c" d="M5 1h6v3H5z"/>
    <path fill="#356056" d="M4 8h2v1h1V8h1V7h1V6h1V5h2v2h-1v1h-1v1H9v1H8v1H6v-1H5V9H4z"/>
  </>,
  memory: <>
    <path fill="#c8558f" d="M1 4h14v5h-2v2h-2v2H9v1H7v-1H5v-2H3V9H1z"/>
    <path fill="#ff91ad" d="M1 4h2V2h4v2h2V2h4v2h2v3h-2v2h-2v2H9v1H7v-1H5V9H3V7H1z"/>
    <path fill="#ffd9cd" d="M3 4h3v1H4v2H3z"/>
  </>,
  focus: <>
    <path fill="#c9bcff" d="M4 3h8v3h-1v1H9v2h2v1h1v3H4v-3h1V9h2V7H5V6H4z"/>
    <path fill="#ffcf76" d="M3 1h10v2H3zM3 13h10v2H3zM5 11h1v-1h4v1h1v2H5zM5 5h6v1H9v1H7V6H5z"/>
    <path fill="#fff8d8" d="M3 1h9v1H3zM3 13h9v1H3z"/>
  </>,
}

export type Shortcut = keyof typeof sprites
export function Pixel({ id }: { id: Shortcut }) {
  return <svg className="pixel" width="20" height="20" viewBox="0 0 16 16" shapeRendering="crispEdges" aria-hidden="true">{sprites[id]}</svg>
}

export function Mascot({ greet }: { greet: () => void }) {
  return <button className="mascot" aria-label="Say hello to WOOD" onClick={greet}>
    <i/><i/><i/><i/>
    <img width="112" height="112" alt="" src="/wood-sprite.png" draggable={false}/>
  </button>
}
