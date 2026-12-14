"""Humi's company knowledge.

Everything here is derived from the site's own content modules and the
verified company facts in seo.py. Nothing is invented: if a service, an
industry or a contact detail is not on the site, Humi does not know it.

Retrieval is keyword scoring over a handful of short documents. That is
enough for a catalogue this size and avoids an embedding API, a vector store
and the cost that comes with them.
"""

import re

from content.faqs import ALL_FAQS
from content.industries import INDUSTRIES
from content.services import SERVICES
from seo import SITE

# Words that carry no retrieval signal.
STOPWORDS = {
    'a', 'an', 'the', 'and', 'or', 'but', 'if', 'of', 'to', 'in', 'on', 'for',
    'with', 'is', 'are', 'was', 'were', 'be', 'been', 'being', 'do', 'does',
    'did', 'have', 'has', 'had', 'i', 'we', 'you', 'they', 'it', 'my', 'our',
    'your', 'their', 'this', 'that', 'these', 'those', 'can', 'could', 'would',
    'should', 'will', 'about', 'from', 'by', 'as', 'at', 'so', 'what', 'how',
    'me', 'us', 'them', 'there', 'here', 'not', 'no', 'yes', 'just', 'very',
    'much', 'more', 'most', 'some', 'any', 'all', 'also', 'need', 'want',
    'like', 'get', 'got', 'make', 'made', 'help', 'please', 'thanks', 'hi',
    'hello', 'hey', 'ok', 'okay', 'well', 'now', 'then', 'than', 'when',
    'where', 'which', 'who', 'why', 'into', 'out', 'up', 'down', 'over',
    'under', 'again', 'still', 'really', 'think', 'know', 'see', 'look',
}

# Weight multipliers per document kind.
KIND_WEIGHT = {
    'profile': 1.4,
    'service': 1.0,
    'industry': 1.0,
    'faq': 0.9,
    'contact': 1.2,
}


def _stem(token):
    """Crude singular/plural fold.

    'rfqs' must reach 'rfq', and 'automations' must reach 'automation'. A real
    stemmer is overkill for a catalogue this size, so only the suffixes that
    actually change matches here are trimmed.
    """
    if len(token) > 4 and token.endswith('ies'):
        return token[:-3] + 'y'
    if len(token) > 4 and token.endswith(('sses', 'shes', 'ches', 'xes')):
        return token[:-2]
    if len(token) > 3 and token.endswith('s') and not token.endswith(('ss', 'us', 'is')):
        return token[:-1]
    return token


def _tokens(text):
    return [_stem(t) for t in re.findall(r'[a-z0-9]+', (text or '').lower())
            if t not in STOPWORDS and len(t) > 2]


# A visitor rarely uses the same word as the knowledge base ("located" versus
# "office", "price" versus "cost"). Expanding a few high-value terms is cheaper
# and more predictable than loosening the scorer for every query.
SYNONYMS = {
    # Keys are stems produced by _stem, which is deliberately light, so the
    # surface forms of "locate" all need listing.
    'locate': ['office', 'address', 'country'],
    'located': ['office', 'address', 'country'],
    'location': ['office', 'address', 'country'],
    'headquarter': ['office', 'address'],
    'headquarters': ['office', 'address'],
    'based': ['office', 'country'],
    'price': ['cost', 'budget', 'pricing'],
    'pricing': ['cost', 'budget'],
    'budget': ['cost', 'price'],
    'cost': ['price', 'budget'],
    'cheap': ['cost', 'price'],
    'hire': ['partner', 'consult'],
    'agency': ['partner', 'consult'],
    'distributor': ['wholesal', 'b2b'],
    'wholesaler': ['wholesal', 'b2b'],
    'factory': ['manufactur'],
    'plant': ['manufactur'],
}

# The published address stores an ISO code; visitors write the country name.
COUNTRY_NAMES = {
    'IN': 'India',
    'US': 'United States',
    'GB': 'United Kingdom',
    'AE': 'United Arab Emirates',
    'SG': 'Singapore',
    'DE': 'Germany',
    'NL': 'Netherlands',
    'AU': 'Australia',
    'CA': 'Canada',
    'ZA': 'South Africa',
}


def _expand(tokens):
    """Return {stem: weight} for a query.

    Words the visitor actually typed weigh 1.0; a synonym they did not type
    weighs less, so a passage that matches the literal words still wins over
    one that only matches an inferred synonym.
    """
    weights = {token: 1.0 for token in tokens}
    for token in tokens:
        for synonym in SYNONYMS.get(token, ()):
            weights.setdefault(synonym, 0.45)
    return weights


def _join(value):
    """Flatten the assorted content shapes into plain prose."""
    if not value:
        return ''
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return ' '.join(_join(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        parts = []
        for item in value:
            if isinstance(item, (list, tuple)) and len(item) == 2 and isinstance(item[0], str):
                # ('Label', '/url') pairs — the label carries the meaning.
                parts.append(item[0])
            else:
                parts.append(_join(item))
        return ' '.join(parts)
    return str(value)


def _address(part):
    """Read one component of the published address without assuming it exists."""
    address = SITE.get('address') or {}
    return address.get(part, '') if isinstance(address, dict) else ''


def _build_documents():
    docs = []

    docs.append({
        'kind': 'profile',
        'key': 'company',
        'title': 'About Humisense',
        'text': (
            'Humisense is a global AI automation and intelligent business solutions '
            'company. It designs and implements AI workflow automation, custom AI '
            'agents, intelligent document processing and RFQ automation for '
            'manufacturing, industrial distribution, wholesale and B2B businesses, '
            'professional services firms and small businesses. Humisense is an '
            'implementation partner: it maps how work actually flows, builds the '
            'system, and hands it over with documentation. '
            + _join(SITE.get('description', ''))
        ),
    })

    docs.append({
        'kind': 'contact',
        'key': 'contact',
        'title': 'Contacting Humisense',
        'text': (
            'Email %s for general enquiries. Support is at %s. '
            'Telephone %s. The team replies by email. '
            'The Humisense office and address are located in %s, %s, %s, and the team '
            'works with clients worldwide, so a project does not depend on being '
            'in the same country. '
            'Visitors can also send an enquiry through the contact form on the '
            'website, or ask Humi to prepare a short solution brief.'
            % (SITE['email'], SITE['support_email'], SITE['telephone'],
               _address('locality'), _address('region'),
               COUNTRY_NAMES.get(_address('country'), _address('country')))
        ),
    })

    for service in SERVICES:
        docs.append({
            'kind': 'service',
            'key': service['slug'],
            'title': service.get('h1') or service.get('title'),
            'url': '/' + service['slug'],
            'text': ' '.join([
                service.get('answer', ''),
                service.get('summary', ''),
                _join(service.get('problems')),
                _join(service.get('capabilities')),
                _join(service.get('use_cases')),
                _join(service.get('industries')),
                _join(service.get('technologies')),
                _join(service.get('benefits')),
            ]),
        })

    for industry in INDUSTRIES:
        slug = industry['slug']
        docs.append({
            'kind': 'industry',
            'key': slug,
            'title': industry.get('h1') or industry.get('title'),
            'url': '/industries/' + slug,
            'text': ' '.join([
                industry.get('answer', ''),
                industry.get('summary', ''),
                _join(industry.get('challenges')),
                _join(industry.get('solutions')),
                _join(industry.get('capabilities')),
                _join(industry.get('outcomes')),
            ]),
        })

    for faq in ALL_FAQS:
        docs.append({
            'kind': 'faq',
            'key': faq.get('q', '')[:60],
            'title': faq.get('q', ''),
            'text': ' '.join([faq.get('a', ''), faq.get('more', '')]),
        })

    for doc in docs:
        body = (doc.get('title', '') + ' ' + doc.get('text', ''))
        doc['tokens'] = set(_tokens(body))

    return docs


DOCUMENTS = _build_documents()

# Document frequency per token, computed once. A term that appears in most
# passages ("work", "business") says little about relevance, while a term that
# appears in one or two ("manufacturer", "distributor") says a lot.
_DOC_FREQ = {}
for _doc in DOCUMENTS:
    for _token in _doc['tokens']:
        _DOC_FREQ[_token] = _DOC_FREQ.get(_token, 0) + 1


def _idf(token):
    """Inverse document frequency, scaled to roughly 0.3-3.0."""
    freq = _DOC_FREQ.get(token, 0)
    if not freq:
        return 1.0
    return 1.0 + 2.0 * (1.0 - (freq / len(DOCUMENTS)))


def retrieve(query, limit=3, max_chars=1400):
    """Return the most relevant knowledge passages for a query.

    Scoring is IDF-weighted term overlap, boosted by kind and by an exact title
    match, so a rare discriminating word outranks a common one. Results are
    trimmed so the caller can budget prompt tokens.
    """
    query_weights = _expand(_tokens(query))
    if not query_weights:
        return []

    scored = []
    for doc in DOCUMENTS:
        overlap = query_weights.keys() & doc['tokens']
        if not overlap:
            continue
        score = sum(_idf(t) * query_weights[t] for t in overlap)
        score *= KIND_WEIGHT.get(doc['kind'], 1.0)

        title_tokens = set(_tokens(doc.get('title', '')))
        matched_title = query_weights.keys() & title_tokens
        score += sum(_idf(t) * query_weights[t] for t in matched_title) * 1.5
        # A passage whose title is almost the question itself is the best
        # possible answer, so reward coverage of the title, not just overlap.
        if title_tokens:
            score += len(matched_title) / len(title_tokens) * 2.5
        scored.append((score, doc))

    scored.sort(key=lambda pair: pair[0], reverse=True)

    selected = []
    budget = max_chars
    for score, doc in scored[:limit]:
        text = doc.get('text', '').strip()
        if not text:
            continue
        if len(text) > budget:
            if budget < 200:
                break
            text = text[:budget].rsplit(' ', 1)[0] + '…'
        budget -= len(text)
        selected.append({
            'title': doc.get('title', ''),
            'url': doc.get('url'),
            'text': text,
        })
    return selected


def service_catalogue():
    """Compact list for the system prompt: one line per service."""
    return [
        {'slug': s['slug'], 'name': s.get('eyebrow') or s.get('h1'), 'url': '/' + s['slug']}
        for s in SERVICES
    ]


def industry_catalogue():
    return [
        {'slug': i['slug'], 'name': i.get('eyebrow') or i.get('h1'),
         'url': '/industries/' + i['slug']}
        for i in INDUSTRIES
    ]


def contact_facts():
    return {
        'email': SITE['email'],
        'support_email': SITE['support_email'],
        'telephone': SITE['telephone'],
    }
