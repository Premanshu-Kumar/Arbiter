import type { Profile } from './api';

export type Kind = 'Number' | 'Date' | 'Text';

export function kindOf(dtype: string): Kind {
  if (/^(u?int|float)/i.test(dtype)) return 'Number';
  if (/^datetime/i.test(dtype)) return 'Date';
  return 'Text';
}

// Questions built from the file's own columns
export function suggestQuestions(profile: Profile): string[] {
  const ofKind = (kind: Kind) =>
    profile.column_names.filter((name) => kindOf(profile.dtypes[name]) === kind);
  const isLabel = (name: string) => /(^|[\s_])(id|name|email|phone)$|date/i.test(name);
  const measure = ofKind('Number').filter((name) => !isLabel(name))[0];
  const group = ofKind('Text').filter((name) => !isLabel(name))[0];

  const questions: string[] = [];
  if (measure && group) questions.push(`Average ${measure} by ${group}`);
  if (measure) questions.push(`Top 5 highest ${measure}`);
  if (group) questions.push(`Count by ${group}`);
  if (measure) questions.push(`What is the highest ${measure}?`);
  return questions.slice(0, 3);
}
