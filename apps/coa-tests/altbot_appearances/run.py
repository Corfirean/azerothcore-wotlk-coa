from pathlib import Path
import runpy


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
method = runpy.run_path(str(HERE.parent / 'client_compat/run.py'))['method']
compile_and_run = runpy.run_path(str(HERE.parent / 'vanity_purchase/run.py'))['compile_and_run']


def main():
    source = (ROOT / 'src/server/coa/AscensionCompat.cpp').read_text(encoding='utf-8')
    service = source[source.index('class AscensionCollectionService {'):]
    login = method(service, 'void OnPlayerLogin(')
    socketless = login[login.index('if (player->GetSession() && player->GetSession()->IsSocketClosed())'):
                       login.index('UnlockLocalAppearanceCatalog(')]
    code = r"""
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <mutex>

using uint32 = std::uint32_t;

struct Player
{
    bool bot;
    bool closed;

    Player* GetSession() { return this; }
    bool IsBot() const { return bot; }
    bool IsSocketClosed() const { return closed; }
    Player const& GetGUID() const { return *this; }
    uint32 GetCounter() const { return 0; }
};

struct State
{
    std::array<uint32, 3> ActiveAppearances;
};

void Check(Player session, uint32 appearance, int expectedRefreshes)
{
    Player* player = &session;
    State saved{{0, 0, appearance}};
    State* state = &saved;
    std::array<State*, 1> _playerStates{};
    std::mutex _stateMutex;
    int refreshes = 0;
    bool enteredClientSync = false;
    auto RefreshVisibleItems = [&](Player* wearer)
    {
        std::lock_guard lock(_stateMutex);
        assert(wearer == player);
        assert(_playerStates[wearer->GetGUID().GetCounter()] == state);
        ++refreshes;
    };
    auto login = [&]
    {
        SOCKETLESS_LOGIN
        enteredClientSync = true;
    };
    login();
    assert(enteredClientSync == !session.closed);
    assert(refreshes == expectedRefreshes);
    if (session.closed)
        assert(_playerStates[0] == state);
}

int main()
{
    Check({true, true}, 1, 1);
    Check({true, true}, 0, 0);
    Check({false, true}, 1, 0);
    Check({false, false}, 1, 0);
}
"""
    compile_and_run(code.replace('SOCKETLESS_LOGIN', socketless), 'coa-altbot-appearances-')


if __name__ == '__main__':
    main()
