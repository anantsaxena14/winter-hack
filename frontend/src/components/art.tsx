import { useId } from 'react'

export function Rosette({className=''}:{className?:string}) {
  return <svg aria-hidden="true" className={className} viewBox="0 0 64 64" fill="none" stroke="currentColor" strokeWidth="1.15">
    {Array.from({length:8},(_,i)=><path key={i} transform={`rotate(${i*45} 32 32)`} d="M32 31Q19 19 32 4Q45 19 32 31ZM32 28Q27 19 32 11Q37 19 32 28M32 4V1"/>)}
    <circle cx="32" cy="32" r="5"/><circle cx="32" cy="32" r="30" strokeDasharray="1 4"/>
  </svg>
}

export function Palace({className=''}:{className?:string}) {
  const id=useId()
  return <svg aria-hidden="true" className={className} viewBox="0 0 528 248" fill="none">
    <defs><pattern id={id} width="16" height="16" patternUnits="userSpaceOnUse"><path d="M8 2l6 6-6 6-6-6z" stroke="var(--color-gold-light)" opacity=".17" strokeWidth=".65"/></pattern></defs>
    <path d="M122 248V124q0-22 20-35 1-18 22-27 3-21 34-28 22-6 43-29 23 23 45 29 31 7 34 28 21 9 22 27 20 13 20 35v124" fill="var(--theme-primary-hover)" stroke="var(--color-gold)" strokeWidth="2" transform="translate(55 0)"/>
    <path d="M136 248V128q0-22 19-35 3-16 23-24 5-18 29-25 20-5 34-22 16 17 36 22 24 7 29 25 20 8 23 24 19 13 19 35v120" fill={`url(#${id})`} stroke="var(--color-gold)" strokeWidth="1" transform="translate(55 0)"/>
    <g stroke="#dcb76e" opacity=".45">{[16,79,143,449,499].map((x,i)=><g key={x}><path d={`M${x} 0v${[53,91,40,66,100][i]}`}/><path d={`M${x-5} ${[55,93,42,68,102][i]}l5 9 5-9-5-9z`}/><circle cx={x} cy={[71,109,58,84,118][i]} r="2"/></g>)}<path d="M196 144v104m9-99v99m182-104v104m9-99v99M41 248v-42h81v42m274 0v-37h127v37M40 206q12-12 12-22 26-6 29-27 4 21 30 27 0 10 12 22m274 5q15-15 17-22 37-10 46-32 7 22 46 32 0 7 17 22"/><path d="M48 225h67m293 5h101" strokeDasharray="3 4"/></g>
    <g stroke="#dcad60" strokeWidth="1.1"><path d="M141 0q36 54 75 13M382 13q32 40 67-13M158 0q5 34 35 43M406 0q-3 34-35 43"/>{[157,169,181,194,206,390,403,416,430,442].map((x,i)=><g key={x} transform={`translate(${x} ${[14,23,27,27,21,20,27,28,23,13][i]})`}><circle r="5" fill={i%2?'#db8b37':'#eeb655'}/><circle r="1.5" fill="#f8d796"/></g>)}</g>
    <g transform="translate(221 63)">
      <path d="M21 139q-9 20-13 46h62l5-48-11-34-16-18-18 7z" fill="#d9ac65" stroke="#f6d494"/>
      <path d="M34 49q1-12 17-13 18 1 19 16 2 8-3 15l5 8-6 2q-2 12-12 13l-1 10-16-3 5-14q-10-8-8-34z" fill="#b98253" stroke="#edb880"/>
      <path d="M46 74q8 8 19 5-1 13-14 15l-9-7z" fill="#492f28"/>
      <path d="M30 52q-7-7 2-17-2-12 13-13 8-9 20-3 9 2 13 12-2 14-16 14l-7 8-16-1-4 14z" fill="#8d3849" stroke="#eeb970" strokeWidth="1.3"/>
      <path d="M30 48q13 1 32-23m-30 17q11-3 21-17m-17 26q10 0 29-18m-2-15 7-12 2 17" stroke="#e6af64"/>
      <path d="M34 98q19 31 34 38m-39-31q12 32 37 52m-35-38-7 66m39-35 3 35" stroke="#916039" strokeWidth="2"/>
      <path d="M37 102q-7 34 27 46" stroke="#f2d787" strokeWidth="5" strokeDasharray="2 3"/>
      <path d="M36 129q2 17 15 24l37-13 5 6-39 20q-17 4-25-21" fill="#dcb073" stroke="#9f633c"/>
      <path d="M104 86q-13 17-13 42l5 13q-15 22-22 44h85q-12-32-21-57l-1-37-19-15z" fill="#a63d50" stroke="#e6b66e" strokeWidth="1.5"/>
      <path d="M106 39q-18 4-19 22l-7 9 7 3q2 10 12 10l1 11 16-4-1-17q17-23-9-34z" fill="#ca9060" stroke="#efbd82"/>
      <path d="M88 55q-1-19 13-23 23-9 32 12 5 11 18 46l-11 57-9-38-9-42-9-22q-6 10-25 10z" fill="#783047" stroke="#eeb56b" strokeWidth="1.6"/>
      <path d="M92 50q13-18 24-12 14 14 24 62m-20-61q11 8 25 50l-6 47m-29-43q8 31 27 45m-35-40q5 38 30 45M99 145l-12 40m24-40-3 40m13-37 9 37m5-33 12 33" stroke="#edaf66" strokeWidth="1.3"/>
      <path d="M114 102q-8 30-22 32" stroke="#f4d989" strokeWidth="5" strokeDasharray="2 3"/>
      <path d="M117 125q-7 18-23 25l-20-7 3-7 17 3 13-17" fill="#c68a59" stroke="#edb676"/>
      <path d="M87 64h6m-36-3h5" stroke="#3c2a24" strokeWidth="1.4"/><circle cx="105" cy="67" r="4" stroke="#ffd785"/><path d="M91 56q-9 5-5 14" stroke="#efd084"/>
      <g fill="#eeb66e">{Array.from({length:15},(_,i)=><circle key={i} cx={87+i%5*13+Math.floor(i/5)*2} cy={160+Math.floor(i/5)*10} r="1.4"/>)}</g>
    </g>
  </svg>
}

export function Brand({compact=false}:{compact?:boolean}){return <div className={`flex items-center gap-3 ${compact?'justify-center':''}`}><Rosette className="size-10 shrink-0 text-gold-light"/>{!compact&&<div><div className="font-ceremony text-[27px] leading-none font-semibold tracking-[.14em] text-gold-light">Shaadi</div><div className="mt-2 text-[12px] leading-snug text-paper">Wedding Seating &amp; Event Management</div></div>}</div>}
