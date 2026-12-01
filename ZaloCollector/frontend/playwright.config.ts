import {defineConfig} from '@playwright/test';
export default defineConfig({testDir:'./e2e',workers:1,use:{baseURL:'http://127.0.0.1:8080',channel:'chrome',headless:true,
 viewport:{width:1440,height:1000},trace:'off',screenshot:'only-on-failure'},reporter:'list'});
