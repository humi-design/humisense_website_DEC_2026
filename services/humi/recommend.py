"""Structured solution recommendations.

Choosing a recommendation is application logic, not a model call: the state
already holds the challenge, and the catalogue already describes each
service. Adding a second LLM call here would double the cost of every turn to
produce something the rules already know.
"""

# challenge label -> service slug, in priority order.
CHALLENGE_TO_SERVICE = {
    'rfq handling': 'rfq-automation',
    'quotation preparation': 'quotation-automation',
    'document processing': 'document-automation',
    'lead handling': 'lead-generation-automation',
    'customer support': 'ai-workflow-automation',
    'sales operations': 'sales-automation',
}

# Industry nudges: when a challenge maps to something generic, the industry
# can sharpen the pick.
INDUSTRY_OVERRIDES = {
    ('industrial-distribution', 'quotation preparation'): 'quotation-automation',
    ('manufacturing', 'rfq handling'): 'rfq-automation',
}

CARDS = {
    'rfq-automation': {
        'title': 'AI-Powered RFQ Assistant',
        'description': 'Automate the first pass over incoming RFQs so the team starts from structured data.',
        'points': [
            'Extract specifications and quantities from incoming documents',
            'Organise enquiry details into one consistent record',
            'Prepare a structured quotation draft for review',
        ],
        'workflow': ['Incoming email', 'Document extraction', 'Data validation',
                     'Quotation draft', 'Human approval'],
    },
    'quotation-automation': {
        'title': 'Quotation Automation',
        'description': 'Turn product and pricing data into quotation drafts without retyping.',
        'points': [
            'Match line items to catalogue and pricing rules',
            'Draft quotations in a consistent format',
            'Route anything unusual to a person before it is sent',
        ],
        'workflow': ['Enquiry', 'Item matching', 'Pricing rules', 'Draft', 'Review'],
    },
    'document-automation': {
        'title': 'Intelligent Document Processing',
        'description': 'Read PDFs, scans and spreadsheets and turn them into usable records.',
        'points': [
            'Extract fields from PDFs, scans and Excel files',
            'Validate extracted values against expected formats',
            'Push clean data into the systems the team already uses',
        ],
        'workflow': ['Document', 'OCR / parsing', 'Field extraction', 'Validation', 'System of record'],
    },
    'lead-generation-automation': {
        'title': 'Lead Handling Automation',
        'description': 'Qualify and route enquiries so the right person sees them quickly.',
        'points': [
            'Read and classify incoming enquiries',
            'Route to the right owner with the context attached',
            'Draft a first response for a person to approve',
        ],
        'workflow': ['Enquiry', 'Classification', 'Routing', 'Draft reply', 'Follow-up'],
    },
    'sales-automation': {
        'title': 'Sales Operations Automation',
        'description': 'Keep the pipeline moving by removing the manual admin around it.',
        'points': [
            'Keep CRM records current from email and documents',
            'Trigger follow-ups at the right point',
            'Summarise account activity for the team',
        ],
        'workflow': ['Activity', 'CRM update', 'Follow-up trigger', 'Summary'],
    },
    'ai-workflow-automation': {
        'title': 'Workflow Automation',
        'description': 'Connect the steps around a process so work stops waiting on people.',
        'points': [
            'Map the process including its exceptions',
            'Automate the predictable steps end to end',
            'Keep a human in the loop where judgement is needed',
        ],
        'workflow': ['Trigger', 'Process steps', 'Validation', 'Human check', 'Completion'],
    },
    'ai-agents': {
        'title': 'Custom AI Agent',
        'description': 'A focused agent that handles a defined task with your systems and your rules.',
        'points': [
            'Scoped to one task, with clear boundaries',
            'Uses your APIs and data, not generic knowledge',
            'Escalates to a person when it is unsure',
        ],
        'workflow': ['Request', 'Agent reasoning', 'Tool / API call', 'Result', 'Escalation if unsure'],
    },
    'ai-consulting': {
        'title': 'AI Consulting and Scoping',
        'description': 'Work out what is worth automating before committing to a build.',
        'points': [
            'Review current processes and where time is lost',
            'Identify realistic automation candidates',
            'Produce a scoped implementation plan',
        ],
        'workflow': ['Discovery', 'Process review', 'Prioritisation', 'Scope', 'Plan'],
    },
}

DEFAULT_SLUG = 'ai-consulting'


def recommend_for(state):
    """Return a card dict for the current state, or None if we know too little."""
    if not state:
        return None

    challenge = state.get('challenge')
    industry = state.get('industry')
    slug = None

    if challenge and industry:
        slug = INDUSTRY_OVERRIDES.get((industry, challenge))

    if not slug and challenge:
        slug = CHALLENGE_TO_SERVICE.get(challenge)

    if not slug:
        return None

    card = CARDS.get(slug) or CARDS[DEFAULT_SLUG]
    return {
        'slug': slug,
        'title': card['title'],
        'description': card['description'],
        'points': card['points'],
        'workflow': card['workflow'],
    }


def brief_title(state):
    card = CARDS.get(state.get('recommended_solution') or '')
    if card:
        return card['title']
    return 'AI Solution Brief'
