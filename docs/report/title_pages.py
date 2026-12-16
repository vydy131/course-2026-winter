from docx.oxml import OxmlElement
from docx.oxml.ns import qn

TOPIC = 'Создание платформы для онлайн-голосования с обеспечением прозрачности и верификации'
FULL_NAME = 'Колесников Владислав Геннадьевич'
GENITIVE_NAME = 'Колесникова Владислава Геннадьевича'

REPLACEMENTS = {
    10: TOPIC,
    13: FULL_NAME,
    62: GENITIVE_NAME,
    66: TOPIC,
    68: 'создание платформы онлайн-голосования с прозрачным реестром и независимой проверкой целостности бюллетеней и результатов',
    72: 'Описать методы обеспечения прозрачности и верификации электронных голосований.',
    73: '3.2 Применить методы обеспечения прозрачности и верификации при разработке платформы.',
    77: 'а) теоретической части: ',
    78: '– общая характеристика методов прозрачности, целостности и верификации онлайн-голосований;',
    79: '– постановка технического задания.',
    81: 'б) практической части: ',
    82: '– обоснование выбора среды программирования и технологического стека;',
    83: '– обоснование выбора механизмов хеширования и цифровой подписи;',
    84: '– программная реализация платформы и независимого проверщика результатов.',
    94: '1 Мартин Р. Чистый код. — СПб.: Питер, 2019.',
    95: '2 Мартин Р. Чистая архитектура. — СПб.: Питер, 2020.',
    96: '3 Tragura S. J. C. Building Python Microservices with FastAPI. — Packt Publishing, 2022.',
    97: '4 Myers J., Copeland R. Essential SQLAlchemy. — O’Reilly Media, 2016.',
    98: '5 Mardan A. React Quickly. — Manning Publications, 2017.',
    99: '6 Cherny B. Programming TypeScript. — O’Reilly Media, 2019.',
    100: '7 Obe R. O., Hsu L. S. PostgreSQL: Up and Running. — O’Reilly Media, 2017.',
    101: '8 Poulton N. Docker Deep Dive. — Leanpub, 2020.',
    102: '9 Paar C., Pelzl J. Understanding Cryptography. — Springer, 2010.',
    103: '10 Aumasson J.-P. Serious Cryptography. — No Starch Press, 2017.\n11 Ferguson N., Schneier B., Kohno T. Cryptography Engineering. — Wiley, 2010.\n12 Bernstein D. J. et al. High-speed high-security signatures // CHES 2011. — Springer, 2011. — P. 124–142.',
    120: 'К.В.',
    123: GENITIVE_NAME,
    125: TOPIC,
    127: 'Актуальность: разработки систем электронного голосования, обеспечивающих прозрачность и независимую проверку результатов. В отличие от обычных форм опросов, платформа позволяет участнику проверить включение своего бюллетеня, а наблюдателю — повторить подсчёт по обезличенному реестру без доступа к базе данных.',
    129: 'В первой главе рассмотрены предметная область, существующие платформы, сценарии использования и требования, сформулировано техническое задание.',
    131: 'Во второй главе обоснованы архитектура, модель данных и протокол верификации, в третьей — реализация backend и frontend, в четвёртой — модульное, браузерное и нагрузочное тестирование.',
    133: 'Выводы, сформулированные в заключении, соответствуют цели и задачам, поставленным во введении.',
    134: 'Проанализирована литература в объеме 28 источников.',
    136: 'За время работы студент продемонстрировал самостоятельность, техническую грамотность и ответственный подход. Имеет навыки проектирования, программирования, криптографической верификации и системного тестирования, своевременно представляет результаты работы.',
}


def replace_highlighted(paragraph, replacement):
    highlighted = []
    for run in paragraph.runs:
        properties = run._r.rPr
        highlight = properties.find(qn('w:highlight')) if properties is not None else None
        if highlight is not None and highlight.get(qn('w:val')) == 'yellow':
            highlighted.append(run)
    if not highlighted:
        raise ValueError(f'Ожидалось желтое выделение: {paragraph.text}')
    highlighted[0].text = replacement
    for run in highlighted[1:]:
        run._element.getparent().remove(run._element)


def replace_entire_paragraph(paragraph, replacement):
    runs = paragraph.runs
    runs[0].text = replacement
    properties = runs[0]._r.get_or_add_rPr()
    highlight = properties.find(qn('w:highlight'))
    if highlight is None:
        highlight = OxmlElement('w:highlight')
        properties.append(highlight)
    highlight.set(qn('w:val'), 'yellow')
    for run in runs[1:]:
        run._element.getparent().remove(run._element)


def prepare_title_document(document):
    for page_break in document.paragraphs[46]._p.findall('.//' + qn('w:br')):
        if page_break.get(qn('w:type')) == 'page':
            page_break.getparent().remove(page_break)
    for index, replacement in REPLACEMENTS.items():
        if index == 127:
            replace_entire_paragraph(document.paragraphs[index], replacement)
        else:
            replace_highlighted(document.paragraphs[index], replacement)
    return document
