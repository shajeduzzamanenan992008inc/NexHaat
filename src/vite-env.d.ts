/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_FLASK_API_ORIGIN?: string;
  readonly VITE_PWA_DEV?: string;
  [key: string]: string | boolean | undefined;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
