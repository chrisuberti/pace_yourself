import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import ProductApp from './ProductApp';
import 'leaflet/dist/leaflet.css';
import './styles.css';

const root = document.getElementById('root');
if (!root) throw new Error('The application root is missing.');
const designRoute = new URLSearchParams(location.search).get('design') === '1'
  || ['#studio', '#fieldnotes', '#courseroom'].includes(location.hash);

ReactDOM.createRoot(root).render(
  <React.StrictMode>
    {designRoute ? <App /> : <ProductApp />}
  </React.StrictMode>,
);
