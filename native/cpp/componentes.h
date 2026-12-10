// Tema e componentes visuais da versão C++ (Qt), iguais aos da versão
// Python/Flet: cores, ícones (fonte AutoTEC Icons = Material Icons), botões
// "pílula" com animação de hover, cartões, barras de progresso animadas,
// itens da barra lateral, chips e um layout que quebra linha (como o wrap do Flet).
#pragma once
#include <QtWidgets>
#include <algorithm>
#include <cmath>
#include <functional>

namespace Tema {
inline const QColor Fundo("#1a1a2e"), Superficie("#2d3436"), Cartao("#252941"), Primaria("#00d2ff"),
    Secundaria("#4ecdc4"), Sucesso("#2ecc71"), Aviso("#ffa726"), Erro("#ff6b6b"), Muted("#9aa0b4"),
    Borda("#2f3554"), TextoEscuro("#0b1020"), ContornoTexto("#a0cafd"), ContornoBorda("#8e9099"),
    MenuAtivo("#242a47"), Trilho("#141626"), VerdeBarra("#16C60C");
inline QString familiaIcones = "AutoTEC Icons";
inline QString familiaMono = "Consolas";

inline QColor misturar(const QColor& a, const QColor& b, double t) {
    return QColor::fromRgbF(a.redF() + (b.redF() - a.redF()) * t, a.greenF() + (b.greenF() - a.greenF()) * t,
                            a.blueF() + (b.blueF() - a.blueF()) * t, a.alphaF() + (b.alphaF() - a.alphaF()) * t);
}
inline QColor alfa(QColor c, double a) { c.setAlphaF(a); return c; }
inline QFont fonte(int px, int peso = QFont::Normal) {
    QFont f = QApplication::font();
    f.setPixelSize(px);
    f.setWeight(QFont::Weight(peso));
    return f;
}
inline QFont fonteIcone(int px) {
    QFont f(familiaIcones);
    f.setPixelSize(px);
    return f;
}
}  // namespace Tema

// Códigos dos ícones (Material Icons)
namespace Ic {
inline const QString Shield = QChar(0xe9e0), Dashboard = QChar(0xe871), Terminal = QChar(0xeb8e), BuildCircle = QChar(0xef48),
    VerifiedUser = QChar(0xe8e8), Apps = QChar(0xe5c3), SystemUpdate = QChar(0xe8d7), Speed = QChar(0xe9e4),
    Memory = QChar(0xe322), Storage = QChar(0xe1db), DiscFull = QChar(0xe610), Play = QChar(0xe037),
    Description = QChar(0xe873), Bolt = QChar(0xea0b), Window = QChar(0xf088), Article = QChar(0xef42),
    CheckCircle = QChar(0xe86c), Download = QChar(0xf090), DownloadOffline = QChar(0xf000), Rocket = QChar(0xeb9b),
    Services = QChar(0xf10c), Palette = QChar(0xe40a), Autorenew = QChar(0xe863), SkipNext = QChar(0xe044),
    Stop = QChar(0xe047), Delete = QChar(0xe92e), OpenFull = QChar(0xf1ce), CloseFull = QChar(0xf1cf),
    CheckBox = QChar(0xe834), CheckBoxVazio = QChar(0xe835), Eco = QChar(0xea35), Balance = QChar(0xeaf6),
    Fire = QChar(0xef55), AutoMode = QChar(0xec20), Tune = QChar(0xe429);
}

inline QLabel* rotulo(const QString& texto, int px, const QColor& cor, int peso = QFont::Normal, bool quebrar = false) {
    auto* l = new QLabel(texto);
    l->setFont(Tema::fonte(px, peso));
    l->setStyleSheet(QString("color:%1;background:transparent;border:none;").arg(cor.name(QColor::HexArgb)));
    l->setWordWrap(quebrar);
    return l;
}

inline QLabel* icone(const QString& glifo, int px, const QColor& cor) {
    auto* l = new QLabel(glifo);
    l->setFont(Tema::fonteIcone(px));
    l->setStyleSheet(QString("color:%1;background:transparent;border:none;").arg(cor.name(QColor::HexArgb)));
    l->setAlignment(Qt::AlignCenter);
    l->setFixedSize(px + 2, px + 2);
    return l;
}

inline void pintarIcone(QLabel* l, const QString& glifo, const QColor& cor) {
    l->setText(glifo);
    l->setStyleSheet(QString("color:%1;background:transparent;border:none;").arg(cor.name(QColor::HexArgb)));
}

/// Cartão do Flet: fundo #252941, borda #2f3554, cantos de 14px.
class Cartao : public QFrame {
public:
    explicit Cartao(int padding = 18) {
        setObjectName("cartao");
        setStyleSheet(QString("QFrame#cartao{background:%1;border:1px solid %2;border-radius:14px;}")
                          .arg(Tema::Cartao.name(), Tema::Borda.name()));
        auto* l = new QVBoxLayout(this);
        l->setContentsMargins(padding, padding, padding, padding);
        l->setSpacing(8);
    }
    QVBoxLayout* corpo() { return static_cast<QVBoxLayout*>(layout()); }
};

/// Botão "pílula" (ft.Button preenchido ou ft.OutlinedButton do Flet) com animação de hover.
class Pilula : public QAbstractButton {
    QString glifo;
    QColor cor, corTexto;
    bool contorno;
    int altura;
    double hover = 0;
    QVariantAnimation anim;

public:
    Pilula(const QString& texto, const QString& glifo = {}, QColor cor = Tema::Primaria, QColor corTexto = QColor(),
           bool contorno = false, int altura = 46)
        : glifo(glifo), cor(cor), contorno(contorno), altura(altura) {
        setText(texto);
        this->corTexto = corTexto.isValid() ? corTexto : (contorno ? Tema::ContornoTexto : Tema::TextoEscuro);
        setCursor(Qt::PointingHandCursor);
        setFont(Tema::fonte(14, QFont::Medium));
        setFixedHeight(altura);
        setSizePolicy(QSizePolicy::Fixed, QSizePolicy::Fixed);
        setAttribute(Qt::WA_Hover);
        anim.setDuration(150);
        connect(&anim, &QVariantAnimation::valueChanged, this, [this](const QVariant& v) { hover = v.toDouble(); update(); });
        if (!contorno) {
            auto* sombra = new QGraphicsDropShadowEffect(this);
            sombra->setBlurRadius(6);
            sombra->setOffset(0, 1);
            sombra->setColor(QColor(0, 0, 0, 110));
            setGraphicsEffect(sombra);
        }
    }
    QSize sizeHint() const override {
        QFontMetrics fm(font());
        int w = fm.horizontalAdvance(text()) + 48 + (glifo.isEmpty() ? 0 : 26 - 8);
        return {w, altura};
    }
    void setCorTexto(const QColor& c) { corTexto = c; update(); }

protected:
    void enterEvent(QEnterEvent*) override { anim.stop(); anim.setStartValue(hover); anim.setEndValue(1.0); anim.start(); }
    void leaveEvent(QEvent*) override { anim.stop(); anim.setStartValue(hover); anim.setEndValue(0.0); anim.start(); }
    void paintEvent(QPaintEvent*) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        QRectF r = QRectF(rect()).adjusted(0.5, 0.5, -0.5, -0.5);
        double raio = r.height() / 2;
        if (contorno) {
            QColor fundo = Tema::alfa(corTexto, (isDown() ? 0.18 : 0.08 * hover));
            p.setBrush(fundo);
            p.setPen(QPen(Tema::misturar(Tema::ContornoBorda, Tema::alfa(Tema::ContornoTexto, 0.8), hover), 1));
        } else {
            QColor fundo = isDown() ? cor.darker(125) : Tema::misturar(cor, cor.lighter(115), hover);
            p.setBrush(fundo);
            p.setPen(Qt::NoPen);
        }
        p.drawRoundedRect(r, raio, raio);
        QFontMetrics fm(font());
        int larguraTexto = fm.horizontalAdvance(text());
        int total = larguraTexto + (glifo.isEmpty() ? 0 : 26);
        int x = (width() - total) / 2;
        p.setPen(corTexto);
        if (!glifo.isEmpty()) {
            p.setFont(Tema::fonteIcone(18));
            p.drawText(QRect(x, 0, 18, height()), Qt::AlignCenter, glifo);
            x += 26;
        }
        p.setFont(font());
        p.drawText(QRect(x, 0, larguraTexto + 2, height()), Qt::AlignVCenter | Qt::AlignLeft, text());
    }
};

/// Botão redondo só com ícone (limpar/expandir o console).
class BotaoIcone : public QAbstractButton {
    double hover = 0;
    QVariantAnimation anim;

public:
    explicit BotaoIcone(const QString& glifo) {
        setText(glifo);
        setFixedSize(40, 40);
        setCursor(Qt::PointingHandCursor);
        anim.setDuration(150);
        connect(&anim, &QVariantAnimation::valueChanged, this, [this](const QVariant& v) { hover = v.toDouble(); update(); });
    }

protected:
    void enterEvent(QEnterEvent*) override { anim.stop(); anim.setStartValue(hover); anim.setEndValue(1.0); anim.start(); }
    void leaveEvent(QEvent*) override { anim.stop(); anim.setStartValue(hover); anim.setEndValue(0.0); anim.start(); }
    void paintEvent(QPaintEvent*) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        p.setPen(Qt::NoPen);
        p.setBrush(QColor(255, 255, 255, int(20 * hover + (isDown() ? 28 : 0))));
        p.drawEllipse(rect());
        p.setPen(Tema::Muted);
        p.setFont(Tema::fonteIcone(22));
        p.drawText(rect(), Qt::AlignCenter, text());
    }
};

/// Barra de progresso com animação (valor < 0 = "trabalhando", sem porcentagem).
class Barra : public QWidget {
    QColor cor;
    double valor = 0, mostrado = 0, fase = 0;
    int raio;
    QVariantAnimation anim;
    QTimer giro;

public:
    Barra(QColor cor, int altura = 8, int raio = 0) : cor(cor), raio(raio) {
        setFixedHeight(altura);
        setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Fixed);
        anim.setDuration(400);
        anim.setEasingCurve(QEasingCurve::OutCubic);
        connect(&anim, &QVariantAnimation::valueChanged, this, [this](const QVariant& v) { mostrado = v.toDouble(); update(); });
        giro.setInterval(16);
        connect(&giro, &QTimer::timeout, this, [this] { fase = std::fmod(fase + 16.0 / 1600.0, 1.0); update(); });
    }
    void setCor(const QColor& c) { cor = c; update(); }
    void setValor(double v) {
        valor = v;
        if (v < 0) { if (!giro.isActive()) giro.start(); update(); return; }
        giro.stop();
        anim.stop();
        anim.setStartValue(mostrado);
        anim.setEndValue(std::clamp(v, 0.0, 1.0));
        anim.start();
    }

protected:
    void paintEvent(QPaintEvent*) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        p.setPen(Qt::NoPen);
        QPainterPath trilho;
        trilho.addRoundedRect(QRectF(rect()), raio, raio);
        p.setClipPath(trilho);
        p.fillRect(rect(), Tema::Trilho);
        p.setBrush(cor);
        if (valor < 0) {
            double w = width() * 0.35;
            double x = width() * 1.35 * fase - w;
            p.drawRoundedRect(QRectF(x, 0, w, height()), raio, raio);
        } else {
            p.drawRoundedRect(QRectF(0, 0, width() * mostrado, height()), raio, raio);
        }
    }
};

/// Item da barra lateral (fundo e borda azul quando selecionado).
class ItemMenu : public QAbstractButton {
    QString glifo;
    bool ativo = false;
    double hover = 0, sel = 0;
    QVariantAnimation animHover, animSel;

public:
    ItemMenu(const QString& texto, const QString& glifo) : glifo(glifo) {
        setText(texto);
        setFixedHeight(46);
        setCursor(Qt::PointingHandCursor);
        setFont(Tema::fonte(14, QFont::Medium));
        for (auto* a : {&animHover, &animSel}) a->setDuration(180);
        connect(&animHover, &QVariantAnimation::valueChanged, this, [this](const QVariant& v) { hover = v.toDouble(); update(); });
        connect(&animSel, &QVariantAnimation::valueChanged, this, [this](const QVariant& v) { sel = v.toDouble(); update(); });
    }
    void setAtivo(bool a) {
        if (a == ativo) return;
        ativo = a;
        animSel.stop();
        animSel.setStartValue(sel);
        animSel.setEndValue(a ? 1.0 : 0.0);
        animSel.start();
    }

protected:
    void enterEvent(QEnterEvent*) override { animHover.stop(); animHover.setStartValue(hover); animHover.setEndValue(1.0); animHover.start(); }
    void leaveEvent(QEvent*) override { animHover.stop(); animHover.setStartValue(hover); animHover.setEndValue(0.0); animHover.start(); }
    void paintEvent(QPaintEvent*) override {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        QPainterPath forma;
        forma.addRoundedRect(QRectF(rect()), 10, 10);
        p.setClipPath(forma);
        QColor fundo = Tema::misturar(QColor(255, 255, 255, int(13 * hover)), Tema::MenuAtivo, sel);
        p.fillRect(rect(), fundo);
        p.fillRect(QRectF(0, 0, 3 * sel, height()), Tema::Primaria);
        p.setPen(Tema::misturar(Tema::Muted, Tema::Primaria, sel));
        p.setFont(Tema::fonteIcone(20));
        p.drawText(QRect(16, 0, 20, height()), Qt::AlignCenter, glifo);
        p.setPen(Qt::white);
        p.setFont(font());
        p.drawText(QRect(48, 0, width() - 56, height()), Qt::AlignVCenter | Qt::AlignLeft, text());
    }
};

inline QLabel* chip(const QString& texto, const QColor& cor) {
    auto* l = new QLabel(texto);
    l->setFont(Tema::fonte(11, QFont::DemiBold));
    l->setStyleSheet(QString("color:%1;background:%2;border-radius:10px;padding:3px 10px;").arg(Tema::TextoEscuro.name(), cor.name()));
    l->setSizePolicy(QSizePolicy::Fixed, QSizePolicy::Fixed);
    return l;
}

inline void pintarChip(QLabel* l, const QString& texto, const QColor& cor) {
    l->setText(texto);
    l->setStyleSheet(QString("color:%1;background:%2;border-radius:10px;padding:3px 10px;").arg(Tema::TextoEscuro.name(), cor.name()));
}

/// Layout que quebra linha (como o Row(wrap=True) do Flet). Baseado no exemplo FlowLayout do Qt.
class FluxoLayout : public QLayout {
    QList<QLayoutItem*> itens;
    int hEsp, vEsp;

    int fazer(const QRect& r, bool apenasMedir) const {
        int x = r.x(), y = r.y(), alturaLinha = 0;
        for (QLayoutItem* item : itens) {
            QSize s = item->sizeHint();
            int proximoX = x + s.width() + hEsp;
            if (proximoX - hEsp > r.right() + 1 && alturaLinha > 0) {
                x = r.x();
                y = y + alturaLinha + vEsp;
                proximoX = x + s.width() + hEsp;
                alturaLinha = 0;
            }
            if (!apenasMedir) item->setGeometry(QRect(QPoint(x, y), s));
            x = proximoX;
            alturaLinha = qMax(alturaLinha, s.height());
        }
        return y + alturaLinha - r.y();
    }

public:
    FluxoLayout(int h = 12, int v = 12) : hEsp(h), vEsp(v) { setContentsMargins(0, 0, 0, 0); }
    ~FluxoLayout() override { while (QLayoutItem* i = takeAt(0)) delete i; }
    void addItem(QLayoutItem* item) override { itens.append(item); }
    int count() const override { return itens.size(); }
    QLayoutItem* itemAt(int i) const override { return itens.value(i); }
    QLayoutItem* takeAt(int i) override { return (i >= 0 && i < itens.size()) ? itens.takeAt(i) : nullptr; }
    Qt::Orientations expandingDirections() const override { return {}; }
    bool hasHeightForWidth() const override { return true; }
    int heightForWidth(int w) const override { return fazer(QRect(0, 0, w, 0), true); }
    void setGeometry(const QRect& r) override { QLayout::setGeometry(r); fazer(r, false); }
    QSize sizeHint() const override { return minimumSize(); }
    QSize minimumSize() const override {
        QSize s;
        for (QLayoutItem* item : itens) s = s.expandedTo(item->minimumSize());
        return s;
    }
};

inline QWidget* linhaH(int espaco, std::initializer_list<QWidget*> filhos, bool esticarNoFim = true) {
    auto* w = new QWidget;
    w->setStyleSheet("background:transparent;");
    auto* l = new QHBoxLayout(w);
    l->setContentsMargins(0, 0, 0, 0);
    l->setSpacing(espaco);
    for (auto* f : filhos) l->addWidget(f, 0, Qt::AlignVCenter);
    if (esticarNoFim) l->addStretch();
    return w;
}

inline QWidget* cabecalho(const QString& titulo, const QString& subtitulo) {
    auto* w = new QWidget;
    auto* l = new QVBoxLayout(w);
    l->setContentsMargins(0, 0, 0, 0);
    l->setSpacing(2);
    l->addWidget(rotulo(titulo, 24, Qt::white, QFont::Bold));
    l->addWidget(rotulo(subtitulo, 13, Tema::Muted, QFont::Normal, true));
    return w;
}

inline QWidget* tituloSecao(const QString& texto, const QString& glifo) {
    return linhaH(8, {icone(glifo, 20, Tema::Primaria), rotulo(texto, 16, Qt::white, QFont::DemiBold)});
}
