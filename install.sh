#!/usr/bin/env sh
# TEDDY — установщик.
#
# Проверяет Python 3.9+, при необходимости предлагает его установить
# и запускает самопроверку проекта. Ничего не меняет без вашего согласия
# и не требует прав администратора.
#
# Использование:
#   sh install.sh            обычная установка (с вопросами)
#   sh install.sh --check    только проверки, ничего не менять
#   sh install.sh --yes      без вопросов (для скриптов)
#   sh install.sh --help     эта справка

set -u

NEED_MAJOR=3
NEED_MINOR=9

MODE=install      # install | check
ASSUME_YES=0

PYTHON=""         # найденный интерпретатор
PY_FLAG=""        # доп. флаг интерпретатора (для "py -3")
PY_VER=""         # "3.12"
OLD_VER=""        # найденная, но слишком старая версия
STUB_FOUND=0      # найден «мёртвая» заглушка WindowsApps
STUB_HINT=""      # текст от заглушки

# --- вывод -------------------------------------------------------------------

use_color() {
    [ -t 1 ] && [ -z "${NO_COLOR:-}" ]
}

if use_color; then
    C_OK=$(printf '\033[32m')
    C_WARN=$(printf '\033[33m')
    C_ERR=$(printf '\033[31m')
    C_OFF=$(printf '\033[0m')
else
    C_OK=""
    C_WARN=""
    C_ERR=""
    C_OFF=""
fi

ok()   { printf '%s[ok]%s %s\n' "$C_OK" "$C_OFF" "$*"; }
warn() { printf '%s[!!]%s %s\n' "$C_WARN" "$C_OFF" "$*"; }
bad()  { printf '%s[!!]%s %s\n' "$C_ERR" "$C_OFF" "$*" >&2; }
info() { printf '     %s\n' "$*"; }
head_() { printf '\n%s\n' "$*"; }

usage() {
    cat <<'EOF'
Установщик TEDDY

  sh install.sh           проверить Python, при необходимости установить его
                          и запустить самопроверку проекта
  sh install.sh --check   только проверки, ничего не менять (exit 0 или 1)
  sh install.sh --yes     не задавать вопросов (удобно для скриптов)
  sh install.sh --help    эта справка

Что делает установщик:
  * ищет python3 (и python) версии 3.9 или новее;
  * если Python нет — предлагает установку (pkg на Termux, apt на Debian/Ubuntu);
  * запускает самопроверку: python3 start.py --selftest;
  * не трогает config.json, state.json, memory.json и teddy_home.

Права администратора не нужны.
EOF
}

# --- поиск Python ------------------------------------------------------------

# probe_python БИН [ФЛАГ] — пробует интерпретатор, заполняет PYTHON/PY_VER.
probe_python() {
    p_bin=$1
    p_flag=${2:-}

    if [ -n "$p_flag" ]; then
        p_out=$("$p_bin" "$p_flag" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>&1)
    else
        p_out=$("$p_bin" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>&1)
    fi
    p_rc=$?

    p_ver=$(printf '%s\n' "$p_out" \
        | sed -n 's/^\([0-9][0-9]*\.[0-9][0-9]*\)$/\1/p' \
        | tail -n 1)

    if [ "$p_rc" -ne 0 ] || [ -z "$p_ver" ]; then
        # Заглушка Microsoft Store печатает своё сообщение и/или код 49.
        case "$p_out" in
            *"Microsoft Store"*|*"App execution aliases"*|*"WindowsApps"*|*"Windows Store"*)
                STUB_FOUND=1
                STUB_HINT=$(printf '%s\n' "$p_out" | grep -v '^[[:space:]]*$' | head -n 1)
                ;;
        esac
        if [ "$p_rc" -eq 49 ] || [ "$p_rc" -eq 9009 ]; then
            STUB_FOUND=1
        fi
        # Файл-заглушка есть в PATH, но Python не запускается.
        p_path=$(command -v "$p_bin" 2>/dev/null || true)
        case "$p_path" in
            *WindowsApps*)
                STUB_FOUND=1
                ;;
        esac
        return 1
    fi

    PYTHON=$p_bin
    PY_FLAG=$p_flag
    PY_VER=$p_ver
    return 0
}

version_ok() {
    v_major=${1%%.*}
    v_minor=${1#*.}
    if [ "$v_major" -gt "$NEED_MAJOR" ]; then
        return 0
    fi
    if [ "$v_major" -eq "$NEED_MAJOR" ] && [ "$v_minor" -ge "$NEED_MINOR" ]; then
        return 0
    fi
    return 1
}

find_python() {
    PYTHON=""
    PY_FLAG=""
    PY_VER=""

    for cand in python3 python; do
        if command -v "$cand" >/dev/null 2>&1; then
            if probe_python "$cand"; then
                if version_ok "$PY_VER"; then
                    return 0
                fi
                OLD_VER=$PY_VER
                PYTHON=""
                PY_VER=""
            fi
        fi
    done

    # Windows: лаунчер py -3.
    if [ -z "$PYTHON" ] && command -v py >/dev/null 2>&1; then
        if probe_python py -3; then
            if version_ok "$PY_VER"; then
                return 0
            fi
            OLD_VER=$PY_VER
            PYTHON=""
            PY_VER=""
        fi
    fi

    return 1
}

run_python() {
    if [ -n "$PY_FLAG" ]; then
        "$PYTHON" "$PY_FLAG" "$@"
    else
        "$PYTHON" "$@"
    fi
}

# --- определение системы и способа установки ---------------------------------

IS_TERMUX=0
case "${PREFIX:-}" in
    *com.termux*) IS_TERMUX=1 ;;
esac
if [ "$IS_TERMUX" -eq 0 ]; then
    case "${HOME:-}" in
        */com.termux*) IS_TERMUX=1 ;;
    esac
fi

OS_NAME=$(uname -s 2>/dev/null || echo unknown)

# install_kind: pkg | apt | brew | none
install_kind() {
    if [ "$IS_TERMUX" -eq 1 ] && command -v pkg >/dev/null 2>&1; then
        echo pkg
        return
    fi
    if [ "$OS_NAME" = "Darwin" ] && command -v brew >/dev/null 2>&1; then
        echo brew
        return
    fi
    if [ "$OS_NAME" = "Linux" ] && command -v apt-get >/dev/null 2>&1; then
        echo apt
        return
    fi
    echo none
}

install_command() {
    case "$1" in
        pkg)
            if [ "$ASSUME_YES" -eq 1 ]; then echo "pkg install -y python"
            else echo "pkg install python"; fi ;;
        apt)
            if [ "$ASSUME_YES" -eq 1 ]; then echo "apt-get install -y python3"
            else echo "apt-get install python3"; fi ;;
        brew) echo "brew install python" ;;
        *) echo "" ;;
    esac
}

print_python_help() {
    head_ "Как установить Python 3.9+:"
    kind=$(install_kind)
    case "$kind" in
        pkg)
            info "Termux:  pkg install python"
            ;;
        apt)
            if [ "$(id -u 2>/dev/null || echo 1)" -eq 0 ]; then
                info "Debian/Ubuntu:  apt install python3"
            else
                info "Debian/Ubuntu:  apt install python3   (от имени root)"
                info "Если удобнее с sudo — попросите взрослых или сделайте сами вручную:"
                info "    sudo apt install python3"
                info "Установщик сам sudo не запускает."
                info "Без прав администратора можно поставить Python вручную"
                info "(python.org, pyenv, conda) — установщику это тоже подходит."
            fi
            ;;
        brew)
            info "macOS:  brew install python3   (или установщик с python.org)"
            ;;
        *)
            info "Скачайте Python 3.9+ с https://www.python.org/downloads/"
            ;;
    esac

    if [ "$STUB_FOUND" -eq 1 ]; then
        head_ "Похоже, python3 — это заглушка Microsoft Store, а не настоящий Python."
        info "Она открывает магазин приложений вместо запуска программы."
        if [ -n "$STUB_HINT" ]; then
            info "Ответ системы: $STUB_HINT"
        fi
        info "Что сделать (любой вариант):"
        info "  1. Отключить заглушку: Параметры -> Приложения -> Дополнительные"
        info "     параметры -> Псевдонимы выполнения приложений -> выключить"
        info "     python.exe и python3.exe."
        info "  2. Или поставить Python из Store (Python 3.12) — заработает сразу."
        info "  3. Или из PowerShell: winget install -e --id Python.Python.3.12"
        info "После установки отметьте «Add Python to PATH»."
    fi
}

# --- режим --check ------------------------------------------------------------

do_check() {
    head_ "Проверка окружения TEDDY"

    if [ ! -f "$ROOT/start.py" ]; then
        bad "Не найден $ROOT/start.py — запустите install.sh из папки проекта."
        return 1
    fi
    ok "Файлы проекта на месте: $ROOT"

    if ! find_python; then
        if [ -n "$OLD_VER" ]; then
            warn "Найден Python $OLD_VER, но нужен $NEED_MAJOR.$NEED_MINOR или новее."
        else
            warn "Python 3 не найден."
        fi
        print_python_help
        head_ "Итог: нужен Python $NEED_MAJOR.$NEED_MINOR+."
        return 1
    fi

    ok "Python $PY_VER ($PYTHON${PY_FLAG:+ $PY_FLAG}) — подходит"
    head_ "Итог: всё готово. Запуск: python start.py"
    return 0
}

# --- основная установка -------------------------------------------------------

ask_yes() {
    a_q=$1
    if [ "$ASSUME_YES" -eq 1 ]; then
        return 0
    fi
    if [ ! -t 0 ]; then
        warn "Нет ввода с клавиатуры — ничего не меняю."
        info "Для неинтерактивной установки добавьте флаг --yes."
        return 1
    fi
    printf '     %s [y/N] ' "$a_q"
    if ! read -r a_ans; then
        return 1
    fi
    case "$a_ans" in
        y|Y|yes|YES|д|Д|да|ДА) return 0 ;;
        *) return 1 ;;
    esac
}

do_install() {
    head_ "Установка TEDDY"

    if [ ! -f "$ROOT/start.py" ]; then
        bad "Не найден $ROOT/start.py — запустите install.sh из папки проекта."
        return 1
    fi
    ok "Папка проекта: $ROOT"

    # Ничего своё не создаём и не перезаписываем — повторный запуск безопасен.
    for f in config.json state.json memory.json; do
        if [ -f "$ROOT/$f" ]; then
            info "Ваш $f уже есть — оставляю как есть."
        fi
    done

    head_ "Шаг 1. Проверка Python"

    if find_python; then
        ok "Python $PY_VER найден ($PYTHON${PY_FLAG:+ $PY_FLAG}) — ставить нечего."
    else
        if [ -n "$OLD_VER" ]; then
            warn "Найден Python $OLD_VER, но нужен $NEED_MAJOR.$NEED_MINOR или новее."
        elif [ "$STUB_FOUND" -eq 1 ]; then
            warn "python3 не работает: это заглушка Microsoft Store, а не Python."
        else
            warn "Python 3 не найден."
        fi

        kind=$(install_kind)
        cmd=$(install_command "$kind")

        if [ -z "$cmd" ]; then
            print_python_help
            return 1
        fi

        head_ "Шаг 2. Установка Python"
        info "Предлагаю выполнить: $cmd"

        # Без прав администратора: apt не запускаем от обычного пользователя.
        if [ "$kind" = "apt" ] && [ "$(id -u 2>/dev/null || echo 1)" -ne 0 ]; then
            warn "Для apt нужны права администратора, а установщик их не просит."
            print_python_help
            return 1
        fi

        if ! ask_yes "Установить Python сейчас?"; then
            info "Хорошо, ничего не устанавливаю."
            print_python_help
            return 1
        fi

        # shellcheck disable=SC2086
        if ! $cmd; then
            bad "Установка не удалась. Попробуйте вручную — команда выше."
            print_python_help
            return 1
        fi

        head_ "Шаг 3. Повторная проверка"
        if ! find_python; then
            bad "Python всё ещё не найден. Возможно, нужно открыть новое окно терминала."
            print_python_help
            return 1
        fi
        ok "Python $PY_VER установлен."
    fi

    head_ "Шаг 4. Самопроверка проекта"
    info "Команда: $PYTHON $ROOT/start.py --selftest"
    printf '\n'

    if ( cd "$ROOT" && run_python start.py --selftest ); then
        printf '\n'
        ok "Самопроверка пройдена."
    else
        printf '\n'
        bad "Самопроверка не прошла — это не поломка, её можно разобрать."
        printf '\n'
        bad "Самопроверка не прошла — это не поломка, её можно разобрать."
        info "Выполните: $PYTHON start.py doctor"
        info "Он покажет, что не так, и при желании починит: $PYTHON start.py doctor --fix"
        return 1
    fi

    printf '\n'
    printf '%sГотово! Запуск: python start.py%s\n' "$C_OK" "$C_OFF"
    info "Если команды python нет, тот же запуск работает как: python3 start.py"
    return 0
}

# --- разбор аргументов --------------------------------------------------------

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" 2>/dev/null && pwd) || ROOT=""
if [ -z "$ROOT" ]; then
    bad "Не удалось определить папку проекта."
    exit 1
fi

while [ $# -gt 0 ]; do
    case "$1" in
        --check) MODE=check ;;
        -y|--yes) ASSUME_YES=1 ;;
        -h|--help) usage; exit 0 ;;
        *)
            bad "Неизвестный параметр: $1"
            usage >&2
            exit 2
            ;;
    esac
    shift
done

if [ "$MODE" = "check" ]; then
    if do_check; then
        exit 0
    fi
    exit 1
fi

if do_install; then
    exit 0
fi
exit 1
