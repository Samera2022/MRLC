import {defineConfig,loadEnv} from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig(({mode})=>{
  const env=loadEnv(mode,process.cwd(),'VITE_');
  // Non-secret public configuration; auth must be managed separately.
  return {plugins:[react()],server:{port:5173,proxy:{'/api':{target:'http://127.0.0.1:8080',changeOrigin:true}}},build:{outDir:'dist'},define:{
    __MRLC_PUBLIC_CONFIG__:JSON.stringify({
      VITE_DATA_SOURCE:env.VITE_DATA_SOURCE??'http',
      VITE_API_BASE_URL:env.VITE_API_BASE_URL??'/',
      VITE_EVENTS_URL:env.VITE_EVENTS_URL??'/api/v1/events'
    })
  }};
});
