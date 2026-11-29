import { onBeforeUnmount,watch,type Ref } from 'vue';
// A filter changed while a previous read was pending must still load its latest value.
// Writes retain useAction's single-flight guard; only read refreshes are queued.
export function useQueuedRead(busy:Ref<boolean>,run:(operation:()=>Promise<unknown>)=>Promise<boolean>) {
  let queued:(()=>Promise<unknown>)|undefined,disposed=false;
  function flush(){if(disposed||busy.value||!queued)return;const operation=queued;queued=undefined;void run(operation);}
  const stop=watch(busy,value=>{if(!value)flush();});
  onBeforeUnmount(()=>{disposed=true;queued=undefined;stop();});
  return (operation:()=>Promise<unknown>)=>{queued=operation;flush();};
}
