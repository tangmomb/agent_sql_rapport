from pathlib import Path

from sql_report_agent.render.pdf import PdfRenderer
from sql_report_agent.store import ResultStore
from sql_report_agent.tools.charts import ChartStore
from sql_report_agent.tools.report import NumberAudit, PreparedReport, ReportSection
from sql_report_agent.tools.sql import SqlResult

root = Path('output/pdf')
data = SqlResult(
    ('Format éditorial', 'Vues acquises', 'Vidéos'),
    ('text', 'integer', 'integer'),
    (('Témoignages et parcours étudiants', 18420, 12),
     ('Découvrir les métiers', 14650, 8),
     ('Vie du campus et événements', 9270, 15),
     ('Conseils pour les admissions', 6840, 6)),
)
results = ResultStore()
result_id = results.add(data)
for theme in ('ionis', 'default'):
    charts = ChartStore(Path('tmp/pdfs') / theme, results,
                        accent='#ba252b' if theme == 'ionis' else '#167f7a',
                        background='#fcfaf7' if theme == 'ionis' else 'white')
    chart = charts.create(result_id, 'bar', 'Format éditorial', 'Vues acquises',
                          'Audience acquise par format éditorial')
    report = PreparedReport(
        'Audience et performance éditoriale',
        'Les témoignages étudiants et les contenus métiers concentrent la plus grande '
        'part de l’audience acquise. La fréquence de publication ne suffit pas à expliquer '
        'les écarts : il faut aussi comparer la durée d’exposition de chaque vidéo.',
        (
            ReportSection('Comprendre les moteurs de l’audience',
                          'Les contenus qui rendent les parcours concrets suscitent le plus '
                          'd’intérêt. Les témoignages permettent de se projeter dans une formation, '
                          'tandis que les vidéos métiers éclairent ses débouchés.', None, data),
            ReportSection('Comparer les formats éditoriaux',
                          'La comparaison ci-dessous porte sur les vues acquises pendant la '
                          'période observée. Elle distingue les principaux formats de la chaîne.',
                          chart, None),
            ReportSection('Orienter les prochaines publications',
                          'Renforcer les témoignages et les présentations de métiers, puis '
                          'mesurer les résultats à durée d’exposition comparable. Conserver '
                          'les contenus de vie du campus pour documenter l’expérience étudiante.',
                          None, None),
        ), NumberAudit(0, ()),
    )
    path = PdfRenderer(source='Données de démonstration | Aperçu du template', theme=theme).write(
        report, root / f'apercu-design-{theme}.pdf',
        question='Quels contenus portent l’audience de la chaîne ?',
    )
    print(path)
