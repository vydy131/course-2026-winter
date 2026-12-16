import os
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION_START
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from docxcompose.composer import Composer

from title_pages import prepare_title_document

ROOT = Path(__file__).resolve().parents[2]
TITLE = Path(
    os.environ.get(
        'TITLE_DOCX',
        '/Users/vydy131/Downloads/Курсовая_2026_зима/титульник КП Свистунов.docx',
    )
)
OUTPUT = ROOT / 'docs' / 'report' / 'Transparent_Vote_Report.docx'
BODY_OUTPUT = ROOT / 'docs' / 'report' / 'Transparent_Vote_Body.docx'
DIAGRAMS = ROOT / 'attachments' / 'diagrams' / 'rendered'
SCREENSHOTS = ROOT / 'attachments' / 'screenshots'


def set_next_style(style, next_style):
    element = style.element.find(qn('w:next'))
    if element is None:
        element = OxmlElement('w:next')
        style.element.insert(1, element)
    element.set(qn('w:val'), next_style.style_id)


def set_font(style, name, size, bold=None, italic=None):
    style.font.name = name
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.italic = italic
    style.font.color.rgb = RGBColor(0, 0, 0)
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for attr in ('ascii', 'hAnsi', 'cs', 'eastAsia'):
        fonts.set(qn(f'w:{attr}'), name)


def setup_toc_styles(doc):
    for toc_style_name in ('TOC 1', 'TOC 2', 'TOC Heading'):
        try:
            toc_style = doc.styles[toc_style_name]
        except KeyError:
            continue
        set_font(toc_style, 'Times New Roman', 14)
        auto_redefine = toc_style.element.find(qn('w:autoRedefine'))
        if auto_redefine is not None:
            toc_style.element.remove(auto_redefine)


def setup_styles(doc):
    styles = doc.styles
    normal = styles['Normal']
    set_font(normal, 'Times New Roman', 14)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.5

    setup_toc_styles(doc)

    chapter = styles.add_style('Курс_глава', WD_STYLE_TYPE.PARAGRAPH)
    chapter.base_style = styles['Heading 1']
    set_font(chapter, 'Times New Roman', 14, bold=True)
    chapter.font.all_caps = True
    chapter.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    chapter.paragraph_format.page_break_before = True
    chapter.paragraph_format.keep_with_next = True
    chapter.paragraph_format.keep_together = True
    chapter.paragraph_format.space_before = Pt(18)
    chapter.paragraph_format.space_after = Pt(0)
    chapter.paragraph_format.line_spacing = 1.5
    chapter_outline = OxmlElement('w:outlineLvl')
    chapter_outline.set(qn('w:val'), '0')
    chapter.element.get_or_add_pPr().append(chapter_outline)

    section = styles.add_style('Курс_параграф', WD_STYLE_TYPE.PARAGRAPH)
    section.base_style = styles['Heading 2']
    set_font(section, 'Times New Roman', 14, bold=True)
    section.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    section.paragraph_format.keep_with_next = True
    section.paragraph_format.keep_together = True
    section.paragraph_format.space_before = Pt(18)
    section.paragraph_format.space_after = Pt(0)
    section.paragraph_format.line_spacing = 1.5
    section_outline = OxmlElement('w:outlineLvl')
    section_outline.set(qn('w:val'), '1')
    section.element.get_or_add_pPr().append(section_outline)

    body = styles.add_style('Курс_текст', WD_STYLE_TYPE.PARAGRAPH)
    body.base_style = normal
    set_font(body, 'Times New Roman', 14)
    body.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    body.paragraph_format.first_line_indent = Mm(12.5)
    body.paragraph_format.space_after = Pt(0)
    body.paragraph_format.line_spacing = 1.5

    code = styles.add_style('Код', WD_STYLE_TYPE.PARAGRAPH)
    code.base_style = normal
    set_font(code, 'JetBrains Mono', 8)
    code.paragraph_format.first_line_indent = Mm(10)
    code.paragraph_format.space_after = Pt(0)
    code.paragraph_format.line_spacing = 1.0
    shading = OxmlElement('w:shd')
    shading.set(qn('w:val'), 'clear')
    shading.set(qn('w:fill'), 'E7E6E6')
    code.element.get_or_add_pPr().append(shading)

    table_caption = styles.add_style('Курс_подпись_таблицы', WD_STYLE_TYPE.PARAGRAPH)
    table_caption.base_style = normal
    set_font(table_caption, 'Times New Roman', 14, italic=True)
    table_caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    table_caption.paragraph_format.keep_with_next = True
    table_caption.paragraph_format.space_after = Pt(0)
    table_caption.paragraph_format.line_spacing = 1.5

    figure_caption = styles.add_style('Курс_подпись_рисунка', WD_STYLE_TYPE.PARAGRAPH)
    figure_caption.base_style = normal
    set_font(figure_caption, 'Times New Roman', 14)
    figure_caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    figure_caption.paragraph_format.keep_together = True
    figure_caption.paragraph_format.space_after = Pt(0)
    figure_caption.paragraph_format.line_spacing = 1.5

    list_style = styles.add_style('Курс_список', WD_STYLE_TYPE.PARAGRAPH)
    list_style.base_style = body
    set_font(list_style, 'Times New Roman', 14)
    list_style.paragraph_format.left_indent = Mm(12.5)
    list_style.paragraph_format.first_line_indent = Mm(0)
    list_style.paragraph_format.space_after = Pt(0)
    list_style.paragraph_format.line_spacing = 1.5

    toc_heading = styles.add_style('TOC Heading Custom', WD_STYLE_TYPE.PARAGRAPH)
    toc_heading.base_style = styles['Heading 1']
    set_font(toc_heading, 'Times New Roman', 14)
    toc_heading.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    toc_heading.paragraph_format.page_break_before = True
    toc_heading.paragraph_format.space_after = Pt(12)
    toc_heading.paragraph_format.line_spacing = 1.5
    outline = OxmlElement('w:outlineLvl')
    outline.set(qn('w:val'), '9')
    toc_heading.element.get_or_add_pPr().append(outline)

    set_next_style(chapter, section)
    set_next_style(section, body)
    set_next_style(code, body)


def paragraph(doc, text, style='Курс_текст'):
    return doc.add_paragraph(text, style=style)


def chapter(doc, text):
    return paragraph(doc, text, 'Курс_глава')


def section(doc, text):
    return paragraph(doc, text, 'Курс_параграф')


def subheading(doc, text):
    p = paragraph(doc, text)
    p.runs[0].bold = True
    p.paragraph_format.keep_with_next = True
    return p


def bullets(doc, items):
    for item in items:
        paragraph(doc, f'– {item}', 'Курс_список')


def code_block(doc, text):
    for line in text.strip('\n').splitlines():
        paragraph(doc, line or ' ', 'Код')


def table(doc, number, title, headers, rows, widths=None):
    paragraph(doc, f'Таблица {number} – {title}', 'Курс_подпись_таблицы')
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.style = 'Table Grid'
    tbl.autofit = True
    hdr = tbl.rows[0]
    tr_pr = hdr._tr.get_or_add_trPr()
    repeat = OxmlElement('w:tblHeader')
    repeat.set(qn('w:val'), 'true')
    tr_pr.append(repeat)
    for index, value in enumerate(headers):
        cell = hdr.cells[index]
        cell.text = str(value)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        for p in cell.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in p.runs:
                run.bold = True
                run.font.name = 'Times New Roman'
                run.font.size = Pt(11)
    for row in rows:
        cells = tbl.add_row().cells
        for index, value in enumerate(row):
            cells[index].text = str(value)
            cells[index].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for p in cells[index].paragraphs:
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.0
                for run in p.runs:
                    run.font.name = 'Times New Roman'
                    run.font.size = Pt(11)
    if widths:
        for row in tbl.rows:
            for index, width in enumerate(widths):
                row.cells[index].width = Mm(width)
    return tbl


FIGURE = 0


def figure(doc, filename, title, width=150):
    global FIGURE
    FIGURE += 1
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(filename), width=Mm(width))
    paragraph(doc, f'Рисунок {FIGURE} – {title}', 'Курс_подпись_рисунка')


def add_toc(doc):
    paragraph(doc, 'СОДЕРЖАНИЕ', 'TOC Heading Custom')
    p = doc.add_paragraph()
    fld = OxmlElement('w:fldSimple')
    fld.set(qn('w:instr'), 'TOC \\o "1-2" \\h \\z \\u')
    p._p.append(fld)


def add_page_number(section, start):
    section.footer.is_linked_to_previous = False
    footer_p = section.footer.paragraphs[0]
    footer_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    fld = OxmlElement('w:fldSimple')
    fld.set(qn('w:instr'), 'PAGE')
    run = OxmlElement('w:r')
    run_properties = OxmlElement('w:rPr')
    fonts = OxmlElement('w:rFonts')
    for attr in ('ascii', 'hAnsi', 'cs', 'eastAsia'):
        fonts.set(qn(f'w:{attr}'), 'Times New Roman')
    size = OxmlElement('w:sz')
    size.set(qn('w:val'), '28')
    run_properties.append(fonts)
    run_properties.append(size)
    run.append(run_properties)
    text = OxmlElement('w:t')
    text.text = str(start)
    run.append(text)
    fld.append(run)
    footer_p._p.append(fld)
    pg_num = OxmlElement('w:pgNumType')
    pg_num.set(qn('w:start'), str(start))
    section._sectPr.append(pg_num)


def build_body():
    doc = Document()
    setup_styles(doc)
    sec = doc.sections[0]
    sec.page_width = Mm(210)
    sec.page_height = Mm(297)
    sec.left_margin = Mm(30)
    sec.right_margin = Mm(10)
    sec.top_margin = Mm(20)
    sec.bottom_margin = Mm(20)
    sec.start_type = WD_SECTION_START.NEW_PAGE
    add_page_number(sec, 5)
    doc.core_properties.title = 'Создание платформы для онлайн-голосования с обеспечением прозрачности и верификации'
    doc.core_properties.subject = 'Курсовой проект'
    doc.core_properties.author = 'СКФУ'
    doc._body.clear_content()

    add_toc(doc)

    chapter(doc, 'ВВЕДЕНИЕ')
    paragraph(doc, 'Актуальность курсового проекта определяется ростом числа распределённых организаций и команд, которым требуется проводить формальные голосования без личного присутствия участников. Перенос процедуры в веб-среду снижает организационные затраты, но одновременно создаёт проблему доказательства корректности обработки бюллетеней.')
    paragraph(doc, 'Обычная форма обратной связи позволяет получить ответы и рассчитать итоговые числа, однако участник не может самостоятельно проверить, что его выбор не был изменён, удалён или исключён из подсчёта. Даже добросовестный организатор нуждается в техническом механизме, позволяющем подтвердить целостность результатов независимому наблюдателю.')
    paragraph(doc, 'Объектом исследования являются процессы организации и проведения онлайн-голосований ограниченного круга участников. Предметом исследования являются программные методы разделения идентификации участника и бюллетеня, контроля однократного участия и независимой проверки целостности опубликованных результатов.')
    paragraph(doc, 'Целью проекта является разработка платформы онлайн-голосования, позволяющей проводить тайные голосования по списку допущенных пользователей и проверять целостность обезличенных бюллетеней и итогового подсчёта.')
    paragraph(doc, 'Для достижения цели поставлены следующие задачи:')
    bullets(doc, [
        'исследовать предметную область и сравнить существующие решения;',
        'сформулировать функциональные и нефункциональные требования;',
        'спроектировать архитектуру, модель данных и протокол верификации;',
        'реализовать серверное и клиентское приложения;',
        'реализовать публичный экспорт и независимую проверку результатов;',
        'провести модульное, интеграционное, браузерное и нагрузочное тестирование.',
    ])
    paragraph(doc, 'Практическая значимость работы заключается в создании воспроизводимого прототипа, который может применяться студенческими, общественными и небольшими профессиональными объединениями. Открытый формат реестра позволяет наблюдателю выполнить проверку на собственном компьютере без доступа к базе данных и исходному серверному коду.')
    paragraph(doc, 'Методами исследования являются анализ существующих платформ, сравнение архитектурных решений, моделирование угроз, проектирование с использованием C4 и UML, реляционное проектирование, криптографические хеш-функции и цифровые подписи, а также экспериментальная проверка с помощью автоматических и нагрузочных тестов.')
    paragraph(doc, 'Разработанная система получила название Transparent Vote. Она является учебным прототипом прикладного аудита и не претендует на соответствие требованиям государственных избирательных систем. Границы безопасности, включая доверие к серверу и отсутствие сквозного шифрования бюллетеня, рассматриваются явно.')

    chapter(doc, '1. АНАЛИТИЧЕСКАЯ ЧАСТЬ')
    section(doc, '1.1. Описание предметной области')
    paragraph(doc, 'Онлайн-голосование включает регистрацию или идентификацию участника, проверку права доступа, подачу бюллетеня, хранение выборов, закрытие приёма и публикацию итогов. Для доверия к этим операциям требуется не только корректный подсчёт, но и возможность проверить каждый этап без зависимости от заявлений организатора.')
    paragraph(doc, 'Основными свойствами являются правомерность участия, однократность голосования, целостность принятого выбора, тайна голоса, индивидуальная и универсальная проверяемость. Под индивидуальной проверяемостью понимается возможность участника найти собственный бюллетень по квитанции. Универсальная проверяемость позволяет наблюдателю повторить подсчёт по всему реестру.')
    paragraph(doc, 'Указанные свойства образуют проектные противоречия. Публикация имени вместе с выбором упрощает аудит, но нарушает тайну голосования. Скрытие всех записей защищает участников, однако исключает независимый пересчёт. Поэтому учётная запись, факт допуска и содержимое бюллетеня должны быть разделены на уровне модели данных.')
    paragraph(doc, 'Целевой аудиторией являются студенческие советы, учебные группы, небольшие некоммерческие объединения и распределённые команды. Предполагается, что состав участников известен организатору, а число бюллетеней ограничено несколькими тысячами. Защита от принуждения, подтверждение реальной личности и устойчивость к государственному уровню угроз выходят за рамки проекта.')
    section(doc, '1.2. Анализ существующих решений')
    paragraph(doc, 'Для сравнения выбраны четыре платформы с различными подходами к верификации: Helios, Polys, ElectionBuddy и Simply Voting. Сравнение выполнено по научным публикациям и материалам производителей и не заменяет независимый аудит этих продуктов [16–21, 25].')
    table(doc, 1, 'Сравнение существующих решений', ['Решение', 'Проверка', 'Тайна голоса', 'Особенности'], [
        ['Helios', 'Трекер бюллетеня и открытая спецификация', 'Шифрование в браузере, гомоморфный подсчёт', 'Открытый код и строгая криптографическая модель'],
        ['Polys', 'Наблюдение и доказательства в блокчейне', 'Шифрование и слепые подписи', 'Коммерческая распределённая платформа'],
        ['ElectionBuddy', 'Код подтверждения и отчёты', 'Настраиваемые режимы тайного голосования', 'Уведомления, списки, экспорт и аудит'],
        ['Simply Voting', 'Квитанция и обезличенные отчёты', 'Отделение избирателя от бюллетеня', 'Атомарная защита от повторного голосования'],
    ], [30, 48, 45, 47])
    paragraph(doc, 'Helios демонстрирует наиболее сильную криптографическую модель из рассмотренных: выбор шифруется в браузере, а гомоморфный подсчёт позволяет не раскрывать отдельные бюллетени. Реализация аналогичной модели требует специализированного протокола и распределения доверия между несколькими сторонами.')
    paragraph(doc, 'Коммерческие системы подтверждают практическую значимость квитанций, списков допуска, журналов действий и экспорта. Их развитая функциональность сопровождается зависимостью от поставщика и большей сложностью для учебного анализа внутренней реализации.')
    paragraph(doc, 'Нишей Transparent Vote является открытый учебный прототип с локальным развёртыванием, минимальной инфраструктурой, документированным форматом и отдельным проверщиком. Проект не претендует на превосходство над Helios по криптографической стойкости или над коммерческими системами по числу функций.')
    section(doc, '1.3. Сценарии использования')
    paragraph(doc, 'Выделены роли гостя или наблюдателя, избирателя, организатора и администратора. Наблюдатель проверяет опубликованные результаты, избиратель участвует в доступных голосованиях, организатор управляет собственными процедурами, администратор отвечает за пользователей и аудит.')
    bullets(doc, [
        'UC-01: организатор создаёт черновик, варианты, сроки и список допуска, после чего планирует голосование.',
        'UC-02: избиратель получает одноразовый токен участия в активном периоде.',
        'UC-03: избиратель подтверждает выбор и получает подписанную квитанцию.',
        'UC-04: пользователь проверяет квитанцию по публичному идентификатору и хешу.',
        'UC-05: система закрывает приём, а организатор публикует итоги.',
        'UC-06: наблюдатель скачивает реестр и независимо проверяет его.',
        'UC-07: организатор отменяет голосование с обязательной причиной.',
        'UC-08: администратор управляет ролями и блокировкой пользователей.',
    ])
    paragraph(doc, 'Жизненный цикл включает состояния DRAFT, SCHEDULED, ACTIVE, CLOSED, PUBLISHED и CANCELLED. Редактирование разрешено только в черновике. Промежуточные результаты скрыты, а полный обезличенный реестр становится общедоступным только после публикации.')
    figure(doc, DIAGRAMS / 'election-lifecycle.png', 'Жизненный цикл голосования', 150)
    section(doc, '1.4. Требования и техническое задание')
    paragraph(doc, 'По результатам анализа сформулированы 24 функциональных и 14 нефункциональных требований. Каждое требование имеет идентификатор и способ проверки. Основные группы функциональных требований приведены в таблице 2.')
    table(doc, 2, 'Основные функциональные требования', ['Группа', 'Содержание', 'Проверка'], [
        ['Пользователи', 'Регистрация, вход, роли и блокировка', 'API и RBAC-тесты'],
        ['Подготовка', 'Черновик, варианты, сроки и список допуска', 'CRUD и переходы состояний'],
        ['Участие', 'Одноразовый токен и один бюллетень', 'Повторные и параллельные запросы'],
        ['Верификация', 'Хеш-цепочка, квитанция и контрольная точка', 'Known-answer и негативные тесты'],
        ['Результаты', 'Публикация, реестр, JSON и CSV', 'Гостевой доступ и независимый пересчёт'],
        ['Подотчётность', 'Явка, отмена и административный аудит', 'Интеграционные сценарии'],
    ], [30, 92, 48])
    paragraph(doc, 'Нефункциональные требования охватывают Argon2id для паролей, SHA-256 и Ed25519 из проверенной библиотеки, отсутствие персональных данных в экспорте, append-only хранение, атомарность, адаптивность интерфейса, единый формат ошибок и воспроизводимый запуск.')
    table(doc, 3, 'Ключевые нефункциональные требования', ['Категория', 'Показатель'], [
        ['Безопасность', 'Argon2id, SHA-256 и Ed25519; секреты вне Git'],
        ['Конфиденциальность', 'Нет связи бюллетеня с пользователем в схеме и экспорте'],
        ['Надёжность', 'Единая транзакция бюллетеня и погашения права'],
        ['Производительность', 'Чтение p95 < 500 мс; запись p95 < 1000 мс при 20 клиентах'],
        ['Интерфейс', 'Работа от 360 px, клавиатура и видимый фокус'],
        ['Сопровождаемость', 'Ruff, MyPy, ESLint, TypeScript и автоматические тесты'],
        ['Развёртывание', 'Docker Compose и документированный запуск'],
    ], [45, 125])
    paragraph(doc, 'В первую версию входит один вопрос с выбором одного варианта. Отложены множественный и ранговый выбор, несколько вопросов, CSV-импорт, MFA, SSO, сквозное шифрование, mix-net и распределённые подписи. Это позволяет сосредоточить работу на сквозном и проверяемом сценарии.')

    chapter(doc, '2. ПРОЕКТНАЯ ЧАСТЬ')
    section(doc, '2.1. Архитектура системы')
    paragraph(doc, 'Выбрана клиент-серверная архитектура с React SPA, модульным монолитом FastAPI и PostgreSQL. Независимый проверщик поставляется отдельным CLI. Такое решение сохраняет локальные ACID-транзакции и не требует распределённого согласования между сервисами.')
    paragraph(doc, 'Модульный монолит предпочтён микросервисам, поскольку принятие бюллетеня и погашение права участия должны быть атомарными. Блокчейн не применяется: при отсутствии независимых узлов он увеличивает сложность, но не устраняет доверие к серверу ввода и не решает проблему идентификации.')
    figure(doc, DIAGRAMS / 'c4-context.png', 'Диаграмма контекста C4', 150)
    paragraph(doc, 'Контейнерная схема включает браузер, React SPA, Nginx, FastAPI, периодическую задачу жизненного цикла, PostgreSQL и read-only хранилище ключей. Проверяющий CLI выполняется на стороне наблюдателя и не импортирует серверные модули.')
    figure(doc, DIAGRAMS / 'c4-containers.png', 'Диаграмма контейнеров C4', 150)
    paragraph(doc, 'Backend разделён на auth, users, elections, eligibility, ballots, verification, results, audit и common. Типичный модуль содержит router, schemas, service, repository и models. Контроллер выполняет HTTP-обработку, сервис — бизнес-правила, репозиторий — запросы, а криптографические функции не зависят от FastAPI и ORM.')
    figure(doc, DIAGRAMS / 'c4-components.png', 'Диаграмма компонентов backend', 150)
    section(doc, '2.2. Модель безопасности и угроз')
    paragraph(doc, 'Защищаемыми активами являются пароли и сессии, права участия, бюллетени, квитанции, ключи, результаты и журнал аудита. Границы доверия проходят через браузер, HTTPS-канал, backend, PostgreSQL, хранилище ключей и независимого наблюдателя.')
    table(doc, 4, 'Основные угрозы и меры защиты', ['Угроза', 'Мера', 'Остаточный риск'], [
        ['Повторный голос', 'Блокировки, UNIQUE и одна транзакция', 'Несколько аккаунтов одного лица'],
        ['Изменение бюллетеня', 'Append-only и SHA-256 цепочка', 'Пересчёт владельцем ключа'],
        ['Подделка подписи', 'Ed25519 и версионирование ключей', 'Подмена ключа без внешнего fingerprint'],
        ['Деанонимизация', 'Нет FK и публичных метаданных личности', 'Сервер и сетевые журналы'],
        ['Подмена итогов', 'Публичный реестр и независимый пересчёт', 'Наблюдатель может не выполнить проверку'],
        ['Утечка секретов', 'Allowlist журналов и секреты вне Git', 'Ошибки внешней инфраструктуры'],
    ], [37, 76, 57])
    paragraph(doc, 'Пароли обрабатываются Argon2id, доступ предоставляется JWT со сроком действия 60 минут. Токен участия создаётся из 32 случайных байтов и передаётся в base64url. В базе хранится только его SHA-256, а после использования связь с бюллетенем не сохраняется.')
    paragraph(doc, 'Публичный реестр не включает email, имя, user ID, eligibility ID, token ID, IP, user-agent и время подачи. Исключение времени уменьшает возможность корреляции с внешними журналами. Внутренняя метка created_at не экспортируется.')
    paragraph(doc, 'Сервер получает выбор внутри HTTPS-запроса, поэтому решение не является end-to-end verifiable voting. Подпись квитанции доказывает ответ владельца ключа, но не гарантирует правильность отображения вариантов и не исключает создание альтернативной истории владельцем ключа. Независимая публикация fingerprint и head_hash снижает этот риск.')
    section(doc, '2.3. Протокол верификации')
    paragraph(doc, 'Протокол `transparent-vote-v1` использует канонизацию JCS по RFC 8785, SHA-256 [9–11] и Ed25519 [12]. Хеши представляются lowercase hex, подписи и открытые ключи — base64url без padding, идентификаторы — canonical UUID.')
    paragraph(doc, 'При планировании формируется неизменяемый снимок вопроса, описания, сроков и упорядоченных вариантов. Его канонические байты хешируются в config_hash. Первый бюллетень использует config_hash как previous_hash, поэтому цепочка связана с точной конфигурацией.')
    code_block(doc, '''{
  "ballot_id": "UUID",
  "election_id": "UUID",
  "option_id": "UUID",
  "previous_hash": "64 lowercase hex characters",
  "sequence": 1
}''')
    paragraph(doc, 'Хеш вычисляется как SHA-256 от JCS-представления указанного объекта. Для каждой записи проверяются непрерывный номер, принадлежность варианта голосованию и равенство previous_hash хешу предыдущей записи. Время подачи в хеш и публичный экспорт не входит.')
    paragraph(doc, 'Приём выполняется в одной транзакции. Сначала блокируется строка голосования, затем токен и допуск. Сервис повторно проверяет время, назначает последовательный номер, сохраняет бюллетень, обновляет head_hash, погашает токен и сохраняет квитанцию. Любая ошибка приводит к откату всех изменений.')
    figure(doc, DIAGRAMS / 'cast-ballot-sequence.png', 'Последовательность подачи бюллетеня', 150)
    paragraph(doc, 'Клиентский ballot_id обеспечивает идемпотентность после сетевого сбоя. Повтор с тем же UUID и option_id возвращает исходную квитанцию без нового бюллетеня. Другой вариант с тем же UUID отклоняется. Связь токена с бюллетенем для этого не сохраняется.')
    paragraph(doc, 'Квитанция и итоговая контрольная точка подписываются Ed25519 над JCS. Контрольная точка содержит ballot_count, config_hash, head_hash, closed_at, election_id, key_id и версию. Для пустого реестра head_hash равен config_hash.')
    table(doc, 5, 'Проверки независимого экспорта', ['Объект', 'Проверка'], [
        ['Формат', 'Версия, типы, UUID, hex и base64url'],
        ['Конфигурация', 'JCS и config_hash, позиции и уникальность вариантов'],
        ['Бюллетени', 'Номера, идентификаторы, previous_hash и ballot_hash'],
        ['Checkpoint', 'Число записей, head_hash, закрытие и Ed25519'],
        ['Результаты', 'Суммы по каждому варианту и все лидеры'],
        ['Доверие', 'Fingerprint ключа из независимого источника'],
    ], [40, 130])
    section(doc, '2.4. Проектирование базы данных')
    paragraph(doc, 'PostgreSQL выбран из-за ACID-транзакций, блокировок строк, уникальных и составных ограничений, внешних ключей и триггеров. Эти возможности позволяют дублировать критические инварианты на уровне хранения, а не только в приложении.')
    figure(doc, DIAGRAMS / 'er-model.png', 'ER-модель данных', 150)
    table(doc, 6, 'Основные сущности базы данных', ['Сущность', 'Назначение'], [
        ['users', 'Учётная запись, Argon2id-хеш, роль и активность'],
        ['verification_keys', 'Публичный Ed25519-ключ и fingerprint'],
        ['elections', 'Параметры, состояние, config/head hash и счётчик'],
        ['election_options', 'Стабильный UUID, текст и позиция варианта'],
        ['eligibilities', 'Допуск и флаг участия без ссылки на бюллетень'],
        ['participation_tokens', 'Хеш токена и состояние ISSUED/USED/REVOKED'],
        ['ballots', 'Обезличенный выбор и хеш-цепочка'],
        ['receipts', 'Подписанная квитанция по ballot_id'],
        ['signed_checkpoints', 'Итоговая подписанная контрольная точка'],
        ['election_results', 'Неизменяемый снимок подсчёта'],
        ['audit_events', 'Управляющие действия без содержимого голоса'],
    ], [50, 120])
    paragraph(doc, 'Бюллетень содержит составной внешний ключ (option_id, election_id), исключающий выбор варианта другого голосования. UNIQUE (election_id, sequence) и ballot_hash предотвращают дубликаты. Частичный индекс допускает только один ISSUED-токен на допуск.')
    paragraph(doc, 'Триггеры запрещают UPDATE и DELETE для ballots, receipts, checkpoints, results и audit. Дополнительные триггеры блокируют изменение конфигурации после планирования, обратный сброс has_voted и недопустимые переходы токенов. Сервисные ошибки остаются основным источником понятных сообщений, а ограничения БД — последним рубежом.')
    section(doc, '2.5. Проектирование REST API')
    paragraph(doc, 'API размещено под `/api/v1` и использует JSON UTF-8. Ошибка содержит стабильный код, сообщение, request_id и details. Подача бюллетеня выполняется по отдельному токену без Bearer JWT, что уменьшает передачу идентичности вместе с выбором.')
    table(doc, 7, 'Основные группы REST API', ['Endpoint', 'Назначение'], [
        ['POST /auth/register, /auth/login', 'Регистрация и получение JWT'],
        ['GET /users/me', 'Текущий профиль'],
        ['POST/GET/PATCH /elections', 'Создание и просмотр голосований'],
        ['PUT /elections/{id}/options', 'Атомарная замена вариантов в черновике'],
        ['POST /elections/{id}/schedule', 'Фиксация конфигурации и планирование'],
        ['POST /elections/{id}/participation-token', 'Выдача или ротация одноразового токена'],
        ['POST /elections/{id}/ballots', 'Атомарная подача и идемпотентный повтор'],
        ['POST /receipts/verify', 'Проверка квитанции'],
        ['POST /elections/{id}/publish', 'Проверка и публикация итогов'],
        ['GET /public/elections/{id}/export.json', 'Полный проверяемый экспорт'],
        ['GET /admin/users, /admin/audit', 'Администрирование и аудит'],
    ], [72, 98])
    paragraph(doc, 'Новый бюллетень возвращает 201, идемпотентный повтор — 200 с той же квитанцией. До публикации публичные endpoint’ы возвращают 404 RESULTS_NOT_PUBLISHED. Экспорт имеет ETag по head_hash. OpenAPI формируется FastAPI автоматически.')
    section(doc, '2.6. Проектирование интерфейса')
    paragraph(doc, 'Основной сценарий строится вокруг необратимого выбора и последующей проверки. Radio group требует один вариант, модальное окно повторяет его перед отправкой, а после успеха отображается квитанция с кнопками скачивания и проверки. Промежуточные результаты не выводятся.')
    paragraph(doc, 'Предусмотрены страницы входа, регистрации, списка и карточки голосования, квитанции, проверки, публичных результатов, панели организатора, пользователей и аудита. Состояния загрузки, пустых списков и ошибок описаны единообразно.')
    figure(doc, DIAGRAMS / 'navigation.png', 'Навигационная схема интерфейса', 150)
    paragraph(doc, 'Доступность обеспечивается семантическими элементами, связанными label, видимым focus-visible, логичным tab order, контрастом и областями нажатия не менее 44×44 px. Мобильная проверка выполняется от 360–390 px без горизонтального переполнения.')

    chapter(doc, '3. РЕАЛИЗАЦИОННАЯ ЧАСТЬ')
    section(doc, '3.1. Организация и стек реализации')
    paragraph(doc, 'Backend реализован на Python, FastAPI, SQLAlchemy 2 и Pydantic 2. Миграции выполняются Alembic, криптография — библиотекой cryptography, канонизация — rfc8785. Frontend использует React, TypeScript и Vite. Локальная инфраструктура включает PostgreSQL 17, backend, Nginx и frontend в Docker Compose [3–9].')
    paragraph(doc, 'Структура разделена на backend, frontend, verifier, docs, attachments, tests и scripts. Зависимости зафиксированы uv.lock и package-lock.json. CI запускает Ruff, MyPy, Pytest, ESLint, TypeScript, Vitest и сборку.')
    code_block(doc, '''backend/app/
├── api/                 # зависимости и ошибки HTTP
├── core/                # конфигурация, БД и безопасность
├── modules/
│   ├── auth/            # регистрация и JWT
│   ├── elections/       # жизненный цикл и допуск
│   ├── ballots/         # атомарная подача
│   ├── verification/    # JCS, хеши и подписи
│   └── public/          # результаты и экспорт
├── migrations/
frontend/src/            # React-страницы и API client
verifier/                # независимый CLI''')
    paragraph(doc, 'Контроллеры не содержат SQL и криптографических алгоритмов. Сервисы управляют транзакциями, а повторно используемые функции вынесены в модуль verification. Это соответствует принципам единой ответственности, разделения интерфейса и DRY.')
    section(doc, '3.2. Реализация атомарной подачи голоса')
    paragraph(doc, 'Перед созданием токена проверяются активность пользователя, допуск и период. При повторном запросе прежний неиспользованный токен отзывается, а новый создаётся из secrets.token_bytes(32). После участия выдача запрещена.')
    paragraph(doc, 'В BallotService последовательно блокируются election и запись токена с допуском. Блокировка election сериализует назначение номеров внутри одного голосования, но не мешает независимым голосованиям обрабатываться параллельно.')
    code_block(doc, '''sequence = election.last_ballot_sequence + 1
ballot = Ballot(
    id=data.ballot_id,
    election_id=election.id,
    option_id=data.option_id,
    sequence=sequence,
    previous_hash=election.head_hash,
)
ballot.ballot_hash = hash_bytes(canonical_payload)
token.status = TokenStatus.USED
eligibility.has_voted = True
election.last_ballot_sequence = sequence
election.head_hash = ballot.ballot_hash''')
    paragraph(doc, 'После вычисления хеша сервер подписывает квитанцию и фиксирует транзакцию. Повторный UUID возвращает существующую квитанцию. Вариант проверяется как по принадлежности в сервисе, так и составным внешним ключом в БД.')
    section(doc, '3.3. Реализация публикации и независимого проверщика')
    paragraph(doc, 'После закрытия формируется контрольная точка. Перед публикацией сервер пересчитывает всю цепочку и суммы, сохраняет неизменяемый ElectionResult и переводит статус в PUBLISHED. При ничьей возвращаются все лидеры, а при пустом реестре список лидеров пуст.')
    paragraph(doc, 'JSON-экспорт включает формат, версию, election, config_hash, ballots, results, checkpoint и public_key. CSV содержит только записи бюллетеней и не заменяет полное доказательство. Публичный ключ выбирается по signing_key_id конкретного голосования, поэтому последующая ротация не нарушает старые экспорты.')
    paragraph(doc, 'Независимый проверщик использует только стандартную библиотеку, cryptography и rfc8785. Он не подключается к БД и не импортирует backend. При успехе выводит VALID, election_id, ballot_count, config_hash, head_hash и fingerprint; при любой ошибке возвращает ненулевой код и причину.')
    code_block(doc, '''uv run transparent-vote-verify export.json \
  --trusted-fingerprint FINGERPRINT \
  --receipt receipt.json''')
    section(doc, '3.4. Реализация пользовательского интерфейса')
    paragraph(doc, 'React-клиент реализует аутентификацию, список голосований, выбор и подтверждение варианта, квитанцию, проверку, публичные результаты и панели организатора и администратора. Access token хранится только в памяти вкладки, а ballot_id сохраняется для повтора запроса.')
    paragraph(doc, 'Стили построены на CSS design tokens и адаптивной сетке. Семантические формы, связанные label, видимый фокус и текстовые статусы обеспечивают доступность. На мобильном экране навигация переносится, а таблицы и хеши не выходят за границы страницы.')
    section(doc, '3.5. Безопасность и журналирование')
    paragraph(doc, 'Закрытый ключ находится в PEM-файле вне Git и монтируется в контейнер только для чтения. Публичный ключ и fingerprint хранятся в БД. При регистрации ключа проверяется, что его идентификатор не связан с другим материалом, что предотвращает незаметную подмену.')
    paragraph(doc, 'Журналируются управляющие действия с actor, election, action, request_id и временем. Тела запросов бюллетеней, Authorization, открытые токены, пароли и закрытые ключи не выводятся. Публичный экспорт дополнительно проверен на отсутствие email.')
    section(doc, '3.6. Запуск и эксплуатация')
    paragraph(doc, 'Скрипт start.sh проверяет зависимости, запускает Docker Desktop на macOS при необходимости, создаёт .env и Ed25519-ключ, собирает контейнеры и ожидает health checks. stop.sh останавливает контейнеры без удаления тома и ключей.')
    code_block(doc, '''./scripts/start.sh
cd backend && uv run python scripts/seed_demo.py
./scripts/stop.sh''')
    paragraph(doc, 'Frontend доступен на http://localhost:8080, backend — на http://localhost:8001, PostgreSQL проброшен на 55432. Демонстрационный seed создаёт пользователей, активное и опубликованное голосования. Его экспорт независимо проверен с результатом VALID.')

    chapter(doc, '4. ТЕСТИРОВАНИЕ И ОБЕСПЕЧЕНИЕ КАЧЕСТВА')
    section(doc, '4.1. Модульное и интеграционное тестирование')
    paragraph(doc, 'Backend проверен пятью тестами: health checks, регистрация и вход, полный цикл голосования, параллельные запросы и append-only ограничение. Независимый проверщик имеет 16 тестов на корректный экспорт и различные нарушения. Frontend имеет компонентный smoke-тест, lint, typecheck и production build.')
    table(doc, 8, 'Результаты автоматических тестов', ['Набор', 'Количество', 'Результат'], [
        ['Backend Pytest', '5', 'Все пройдены'],
        ['Verifier Pytest', '16', 'Все пройдены'],
        ['Playwright', '3', 'Все пройдены дважды'],
        ['Frontend Vitest', '1', 'Пройден'],
        ['Ruff и MyPy', 'Backend', 'Без ошибок'],
        ['ESLint и TypeScript', 'Frontend', 'Без ошибок'],
    ], [55, 45, 70])
    paragraph(doc, 'В тесте параллельности десять запросов одновременно используют один токен и разные UUID. Принят только один бюллетень, остальные запросы получили контролируемый конфликт. Счётчик election равен единице, цепочка корректна. Прямой UPDATE бюллетеня отклонён триггером PostgreSQL.')
    paragraph(doc, 'Негативные тесты проверщика охватывают изменение текста конфигурации, option_id, previous_hash, sequence, результатов и checkpoint, удаление и перестановку записей, неверный fingerprint и подпись квитанции. Каждый случай отклоняется со стабильным кодом.')
    section(doc, '4.2. Браузерное E2E-тестирование')
    paragraph(doc, 'Playwright проверяет реальную подачу голоса, скачивание и проверку квитанции, повторное использование права, публичные результаты и мобильный viewport 390 px. Дополнительный API-assert подтверждает три обезличенных бюллетеня и отсутствие demo.example в экспорте.')
    figure(doc, SCREENSHOTS / 'e2e-receipt-valid.png', 'Успешная проверка квитанции', 150)
    figure(doc, SCREENSHOTS / 'e2e-public-mobile.png', 'Публичные результаты на мобильном экране', 65)
    section(doc, '4.3. Нагрузочное тестирование')
    paragraph(doc, 'Нагрузка выполнена в Grafana k6 на Apple M4 с 24 ГБ RAM без жёстких ограничений контейнеров. Использовались 20 VU. Сценарий чтения выполнялся 60 секунд, сценарий записи включал 1000 уникальных токенов.')
    table(doc, 9, 'Результаты нагрузочного тестирования', ['Сценарий', 'Запросы', 'p95', 'Ошибки'], [
        ['Чтение, 20 VU, 60 с', '34 624', '51,67 мс', '0%'],
        ['Запись, 20 VU, 1000 бюллетеней', '1000 / 1000', '61,8 мс', '0%'],
    ], [65, 40, 30, 35])
    paragraph(doc, 'После записи проверка подтвердила все 1000 хешей и итоговый head_hash. Оба порога NFR выполнены: чтение менее 500 мс и запись менее 1000 мс. Полные summaries сохранены в attachments/exports.')
    section(doc, '4.4. Оценка результатов и ограничения')
    paragraph(doc, 'Функциональная цель достигнута: пользователь может пройти путь от регистрации до публикации и независимой проверки. Однократность подтверждена конкурентным тестом, целостность — негативными модификациями и append-only ограничениями, пригодность интерфейса — браузерными сценариями.')
    paragraph(doc, 'При этом криптографическая проверка подтверждает согласованность опубликованного файла и владение ключом, а не честность сервера при первичном приёме. Для более сильной модели необходимы шифрование на клиенте, независимые подписывающие стороны, внешние временные метки и дополнительные механизмы защиты от принуждения.')

    chapter(doc, 'ЗАКЛЮЧЕНИЕ')
    section(doc, 'Выводы')
    paragraph(doc, 'В ходе проекта разработана платформа Transparent Vote для проведения ограниченных по списку участников тайных голосований. Реализованы подготовка и жизненный цикл, одноразовые права, атомарный приём, квитанции, контрольные точки, публикация и публичный экспорт.')
    paragraph(doc, 'Архитектура разделяет учётную запись, право участия и обезличенный бюллетень. JCS и SHA-256 обеспечивают проверяемую цепочку, Ed25519 подтверждает происхождение квитанций и контрольных состояний, а отдельный CLI позволяет повторить проверку без сервера.')
    section(doc, 'Результаты')
    bullets(doc, [
        '24 функциональных и 14 нефункциональных требований сформулированы и связаны с проверками.',
        'Реализованы FastAPI backend, React frontend, PostgreSQL-миграции и Docker Compose.',
        'Созданы 11 сущностей БД и 9 PlantUML-диаграмм с PNG-версиями.',
        'Backend: 5 тестов; verifier: 16 тестов; Playwright: 3 теста.',
        'Параллельный тест подтвердил ровно один бюллетень при 10 одновременных запросах.',
        'Нагрузка: 34 624 чтения при p95 51,67 мс и 1000 бюллетеней при p95 61,8 мс, ошибок 0%.',
        'Демонстрационный экспорт и цепочка из 1000 бюллетеней успешно проверены.',
    ])
    section(doc, 'Перспективы развития')
    bullets(doc, [
        'сквозное шифрование бюллетеня и доказательства корректности на клиенте;',
        'независимые подписывающие узлы и внешняя фиксация контрольных хешей;',
        'несколько вопросов, множественный и ранговый выбор;',
        'MFA, SSO, приглашения и CSV-импорт участников;',
        'распределённое масштабирование и внешний rate limiter;',
        'дополнительные меры против принуждения и передачи токена.',
    ])

    chapter(doc, 'СПИСОК ЛИТЕРАТУРЫ')
    sources = [
        'Мартин Р. Чистый код: создание, анализ и рефакторинг. — СПб.: Питер, 2019.',
        'Мартин Р. Чистая архитектура. Искусство разработки программного обеспечения. — СПб.: Питер, 2020.',
        'Tragura S. J. C. Building Python Microservices with FastAPI. — Birmingham: Packt Publishing, 2022.',
        'Myers J., Copeland R. Essential SQLAlchemy. 2nd ed. — Sebastopol: O’Reilly Media, 2016.',
        'Mardan A. React Quickly: Painless web apps with React, JSX, Redux, and GraphQL. — Shelter Island: Manning Publications, 2017.',
        'Cherny B. Programming TypeScript: Making Your JavaScript Applications Scale. — Sebastopol: O’Reilly Media, 2019.',
        'Obe R. O., Hsu L. S. PostgreSQL: Up and Running. 3rd ed. — Sebastopol: O’Reilly Media, 2017.',
        'Poulton N. Docker Deep Dive. — London: Leanpub, 2020.',
        'Paar C., Pelzl J. Understanding Cryptography: A Textbook for Students and Practitioners. — Berlin: Springer, 2010.',
        'Aumasson J.-P. Serious Cryptography: A Practical Introduction to Modern Encryption. — San Francisco: No Starch Press, 2017.',
        'Ferguson N., Schneier B., Kohno T. Cryptography Engineering: Design Principles and Practical Applications. — Indianapolis: Wiley, 2010.',
        'Bernstein D. J., Duif N., Lange T., Schwabe P., Yang B.-Y. High-speed high-security signatures // Cryptographic Hardware and Embedded Systems — CHES 2011. — Berlin: Springer, 2011. — P. 124–142.',
        'Menezes A. J., van Oorschot P. C., Vanstone S. A. Handbook of Applied Cryptography. — Boca Raton: CRC Press, 1996.',
        'Hankerson D., Menezes A., Vanstone S. Guide to Elliptic Curve Cryptography. — New York: Springer, 2004.',
        'Anderson R. Security Engineering: A Guide to Building Dependable Distributed Systems. 3rd ed. — Indianapolis: Wiley, 2020.',
        'Adida B. Helios: Web-based Open-Audit Voting // USENIX Security Symposium. 2008. — P. 335–348.',
        'Clarkson M. R., Chong S., Myers A. C. Civitas: Implementation of a Threshold Cryptography Voting System // Computing and Information Science Technical Report. 2008.',
        'Chaum D., Carback R., Clark J., Essex A., Popoveniuc S., Rivest R. L., Ryan P. Y. A., Shen E., Sherman A. T. Scantegrity II: End-to-End Verifiability for Optical Scan Voting Systems Using Invisible Ink Confirmation Codes // USENIX/ACCURATE Electronic Voting Technology Workshop. 2008.',
        'Ryan P. Y. A. Prêt à Voter: a Voter-Verifiable Voting System // IEEE Security & Privacy. 2004. Vol. 2, No. 4. — P. 32–39.',
        'Popoveniuc S., Kelsey J., Regenscheid A. Punchscan: Introduction and System Overview of a High-Integrity Election System // Real-World Electronic Voting: Design, Analysis and Deployment. — Boca Raton: CRC Press, 2016.',
        'Rivest R. L. ThreeBallot: Three Essays on Voter-Verifiable Voting Systems // MIT Computer Science and Artificial Intelligence Laboratory Technical Report. 2006.',
        'Bell S., Benaloh J., Byrne M. D., DeBeauvoir D., Eakin B., Fisher G., Kortum P., McBurnett N., Montoya J., Parker M., Pereira O., Stark P. B., Wallach D. S., Winn M. STAR-Vote: A Secure, Transparent, Auditable, Reliable Voting System // USENIX Journal of Election Technology and Systems. 2013. Vol. 1, No. 1. — P. 18–37.',
        'Springall D., Finkenauer T., Durumeric Z., Kitcat J., Hursti H., MacAlpine M., Halderman J. A. Security Analysis of the Estonian Internet Voting System // ACM SIGSAC Conference on Computer and Communications Security. 2014. — P. 703–715.',
        'Gritzalis D. A. Secure Electronic Voting: State of the Art and Open Issues // ACM SIGCAS Computers and Society. 2002. Vol. 32, No. 4. — P. 3–13.',
        'Khan K. M., Arshad J., Khan M. M. Blockchain for Electronic Voting System—Review and Open Research Challenges // Sensors. 2021. Vol. 21, No. 17. — Article 5874.',
        'Kshetri N., Voas J. Blockchain-Enabled E-Voting // IEEE Software. 2018. Vol. 35, No. 4. — P. 95–99.',
        'Ali S. T., Murray J. An Overview of End-to-End Verifiable Voting Systems // Real-World Electronic Voting: Design, Analysis and Deployment. — Boca Raton: CRC Press, 2016.',
        'Ryan P. Y. A., Bismark D., Heather J., Schneider S., Xia Z. Real-World Electronic Voting: Design, Analysis and Deployment. — Boca Raton: CRC Press, 2016.',
    ]
    for index, source in enumerate(sources, 1):
        paragraph(doc, f'{index}. {source}')

    chapter(doc, 'ПРИЛОЖЕНИЕ 1')
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    section(doc, 'Ключевые фрагменты реализации')
    subheading(doc, 'Канонизация и вычисление хешей')
    code_block(doc, '''def canonical_bytes(payload):
    return rfc8785.dumps(payload)


def hash_bytes(payload):
    return hashlib.sha256(canonical_bytes(payload)).digest()


def ballot_payload(ballot):
    return {
        "ballot_id": str(ballot.id),
        "election_id": str(ballot.election_id),
        "option_id": str(ballot.option_id),
        "previous_hash": ballot.previous_hash.hex(),
        "sequence": ballot.sequence,
    }''')
    subheading(doc, 'Формирование контрольной точки')
    code_block(doc, '''payload = {
    "ballot_count": election.last_ballot_sequence,
    "closed_at": format_time(election.closes_at),
    "config_hash": election.config_hash.hex(),
    "election_id": str(election.id),
    "format": "transparent-vote-checkpoint",
    "head_hash": election.head_hash.hex(),
    "key_id": election.signing_key_id,
    "version": 1,
}
checkpoint = SignedCheckpoint(
    election_id=election.id,
    payload=payload,
    signature=keys.sign(payload),
)''')
    subheading(doc, 'Проверка хеш-цепочки')
    code_block(doc, '''previous = election.config_hash
for index, ballot in enumerate(ballots, 1):
    if ballot.sequence != index:
        raise IntegrityError("Invalid sequence")
    if ballot.previous_hash != previous:
        raise IntegrityError("Broken chain")
    if hash_bytes(ballot_payload(ballot)) != ballot.ballot_hash:
        raise IntegrityError("Invalid ballot hash")
    previous = ballot.ballot_hash
if previous != election.head_hash:
    raise IntegrityError("Invalid head hash")''')
    subheading(doc, 'Ограничение неизменяемости в PostgreSQL')
    code_block(doc, '''CREATE FUNCTION prevent_update_delete() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER ballots_append_only
BEFORE UPDATE OR DELETE ON ballots
FOR EACH ROW EXECUTE FUNCTION prevent_update_delete();''')

    chapter(doc, 'ПРИЛОЖЕНИЕ 2')
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    section(doc, 'Демонстрация работы приложения')
    figure(doc, SCREENSHOTS / 'e2e-elections.png', 'Список голосований избирателя', 150)
    figure(doc, SCREENSHOTS / 'e2e-receipt.png', 'Квитанция после принятия бюллетеня', 150)
    figure(doc, SCREENSHOTS / 'e2e-public-results.png', 'Публичные результаты голосования', 150)
    figure(doc, SCREENSHOTS / 'e2e-already-voted.png', 'Состояние использованного права участия', 150)

    settings = doc.settings.element
    update = OxmlElement('w:updateFields')
    update.set(qn('w:val'), 'true')
    settings.append(update)
    BODY_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(BODY_OUTPUT)

    title_doc = prepare_title_document(Document(TITLE))
    report_section = title_doc.add_section(WD_SECTION_START.NEW_PAGE)
    report_section.left_margin = Mm(30)
    report_section.right_margin = Mm(10)
    report_section.top_margin = Mm(20)
    report_section.bottom_margin = Mm(20)
    add_page_number(report_section, 5)
    composer = Composer(title_doc)
    composer.append(doc)
    composer.save(OUTPUT)
    final_document = Document(OUTPUT)
    setup_toc_styles(final_document)
    final_document.save(OUTPUT)
    print(OUTPUT)


if __name__ == '__main__':
    build_body()
