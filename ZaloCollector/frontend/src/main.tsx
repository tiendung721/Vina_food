import React from 'react';
import {createRoot} from 'react-dom/client';
import {ConfigProvider} from 'antd';
import viVN from 'antd/locale/vi_VN';
import App from './App';
import './style.css';
createRoot(document.getElementById('root')!).render(<React.StrictMode><ConfigProvider locale={viVN}
 theme={{token:{colorPrimary:'#F29F05',colorLink:'#315b32',colorText:'#202733',colorTextSecondary:'#687180',colorBorder:'#e5e5df',colorBorderSecondary:'#eeece6',colorBgLayout:'#faf9f6',borderRadius:10,fontFamily:'Segoe UI, Arial, sans-serif',fontSize:14,controlHeight:38},
 components:{Layout:{siderBg:'#ffffff',headerBg:'#ffffff',bodyBg:'#faf9f6'},Menu:{itemColor:'#4b5563',itemSelectedColor:'#925900',itemSelectedBg:'#fff3d9',itemHoverBg:'#faf8f2',itemHeight:46,itemBorderRadius:10},Button:{primaryColor:'#302108',primaryShadow:'none'},Card:{borderRadiusLG:14},Table:{headerBg:'#faf9f6',headerColor:'#657080',rowHoverBg:'#fffcf5'}}}}><App/></ConfigProvider></React.StrictMode>);
