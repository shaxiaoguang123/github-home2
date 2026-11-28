import React from 'react';
import {createRoot} from 'react-dom/client';
import {animate} from 'motion';
import './style.css';
// The same UI runs using locally available UMD React in the offline development
// environment and React 18 + Vite in normal builds. Motion enhances the route transition.
const g=globalThis as unknown as {React:typeof React;ReactDOM:{render:(node:React.ReactNode,el:HTMLElement)=>void};marginAnimate:(el:Element)=>()=>void};
g.React=React;
g.ReactDOM={render:(node,el)=>createRoot(el).render(node)};
g.marginAnimate=(el)=>{
  if(matchMedia('(prefers-reduced-motion: reduce)').matches||document.documentElement.dataset.motion==='reduced')return ()=>{};
  const animation=animate(el,{opacity:[0.65,1],y:[4,0]},{duration:0.28,ease:[0.2,0.75,0.25,1]});
  return ()=>animation.stop();
};
void import('./app.js');
