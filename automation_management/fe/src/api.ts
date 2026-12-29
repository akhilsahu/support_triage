import { createContext, useContext } from 'react';
import type { AxiosInstance } from 'axios';

export const BotApi = createContext<AxiosInstance | null>(null);

export function useBotApi() {
  const api = useContext(BotApi);
  if (!api) throw new Error('Missing bot session');
  return api;
}
