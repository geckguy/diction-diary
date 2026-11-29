// The topic bank's formats and domains, in diction_diary/topics/bank.py order. No
// endpoint lists them, and the backend refuses any other value.
// tests/topics/test_web_lists.py checks these against the bank.

export const FORMATS: readonly string[] = [
	'opinion',
	'story',
	'explain',
	'describe',
	'argue',
	'compare',
	'hypothetical'
];
export const DOMAINS: readonly string[] = [
	'philosophy',
	'sports',
	'technology',
	'science',
	'history',
	'food',
	'travel',
	'arts_culture',
	'music',
	'business_economics',
	'psychology',
	'nature_environment',
	'everyday_life',
	'society',
	'language'
];
