const memory=new Map();
export const storage=typeof window!=='undefined'&&typeof window.localStorage?.getItem==='function'?window.localStorage:{getItem:key=>memory.get(key)||null,setItem:(key,value)=>memory.set(key,String(value)),removeItem:key=>memory.delete(key)};
