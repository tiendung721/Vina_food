import React from 'react';
import {createRoot} from 'react-dom/client';
import {ConfigProvider} from 'antd';
import viVN from 'antd/locale/vi_VN';
import App from './App';
import './style.css';
createRoot(document.getElementById('root')!).render(<React.StrictMode><ConfigProvider locale={viVN}
 theme={{token:{colorPrimary:'#137269',borderRadius:8,fontFamily:'Segoe UI, Arial, sans-serif',fontSize:16},
 components:{Layout:{siderBg:'#122e32'},Table:{headerBg:'#f4f7f8'}}}}><App/></ConfigProvider></React.StrictMode>);
