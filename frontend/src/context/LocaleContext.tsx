import React, { createContext, useContext, useState } from 'react';
import { TRANSLATIONS, type UiStrings } from '../i18n/translations';
import type { LanguageCode, StateCode } from '../types';

interface LocaleContextValue {
  language: LanguageCode;
  setLanguage: (lang: LanguageCode) => void;
  activeState: StateCode;
  setActiveState: (st: StateCode) => void;
  strings: UiStrings;
}

const LocaleContext = createContext<LocaleContextValue>({
  language: 'en-IN',
  setLanguage: () => {},
  activeState: 'MH',
  setActiveState: () => {},
  strings: TRANSLATIONS['en-IN'],
});

export const useLocale = () => useContext(LocaleContext);

export const LocaleProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [language, setLanguage] = useState<LanguageCode>('en-IN');
  const [activeState, setActiveState] = useState<StateCode>('MH');

  const strings = TRANSLATIONS[language] || TRANSLATIONS['en-IN'];

  return (
    <LocaleContext.Provider value={{ language, setLanguage, activeState, setActiveState, strings }}>
      {children}
    </LocaleContext.Provider>
  );
};
