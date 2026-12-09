import {defineConfig} from '@playwright/test';
export default defineConfig({testDir:'./e2e',testMatch:'managed.spec.ts',workers:1,
 use:{baseURL:'http://127.0.0.1:4174',channel:'chrome',headless:true,viewport:{width:1600,height:1000},trace:'off'},
 webServer:{command:'npm run dev -- --port 4174 --strictPort',url:'http://127.0.0.1:4174',reuseExistingServer:false},
 reporter:'list'});
