import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import '@fontsource/be-vietnam-pro/400.css';
import '@fontsource/be-vietnam-pro/500.css';
import '@fontsource/be-vietnam-pro/600.css';
import '@fontsource/be-vietnam-pro/700.css';
import './styles.css';
import './readability.css';

async function start() {
  // Canvas labels must measure the bundled font, not a temporary fallback.
  if (document.fonts) {
    await Promise.allSettled([400, 500, 600, 700].map(weight =>
      document.fonts.load(`${weight} 14px "Be Vietnam Pro"`, 'Kiểm định dữ liệu · ABC 0123'),
    ));
  }
  createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);
}

void start();
