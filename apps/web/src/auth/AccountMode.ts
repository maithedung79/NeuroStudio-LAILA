import { createContext } from 'react';

/** Mirror server capabilities in the editor. Authorization is enforced by FastAPI. */
export const AccountMode = createContext(false);
