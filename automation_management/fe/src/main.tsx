import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import BotPanel from './BotPanel';

createRoot(document.getElementById('root')!).render(<StrictMode><BotPanel /></StrictMode>);
