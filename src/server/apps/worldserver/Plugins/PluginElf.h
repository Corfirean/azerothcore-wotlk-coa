/*
 * This file is part of the AzerothCore Project. See AUTHORS file for Copyright information
 *
 * This program is free software; you can redistribute it and/or modify it
 * under the terms of the GNU Affero General Public License as published by the
 * Free Software Foundation; either version 3 of the License, or (at your
 * option) any later version.
 *
 * This program is distributed in the hope that it will be useful, but WITHOUT
 * ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
 * FITNESS FOR A PARTICULAR PURPOSE. See the GNU Affero General Public License for
 * more details.
 *
 * You should have received a copy of the GNU General Public License along
 * with this program. If not, see <http://www.gnu.org/licenses/>.
 */

#ifndef _COA_PLUGIN_ELF_H_
#define _COA_PLUGIN_ELF_H_

// Reads a Linux plugin (an ELF64 x86_64 shared object) from its file bytes only: nothing in it is
// mapped or executed. The Linux counterpart of the PE inspection in PluginManager.cpp. Depends on
// the standard library and <elf.h> only, so it can be compiled and tested without the core.

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <elf.h>
#include <string>
#include <vector>

namespace Acore::Plugins::Elf
{
    struct Info
    {
        bool ok = false;
        std::string error;
        std::string section;                  // contents of the requested section, up to the first NUL
        std::vector<std::string> needed;      // DT_NEEDED sonames, in file order
        std::vector<std::string> hostSymbols; // undefined, non-weak global symbols: the plugin needs them from the process
    };

    inline Info Inspect(std::vector<uint8_t> const& file, char const* sectionName)
    {
        Info info;
        auto fail = [&](char const* why) { info.error = why; return info; };
        auto read = [&](uint64_t offset, uint64_t size) -> uint8_t const*
        {
            return offset <= file.size() && size <= file.size() - offset ? file.data() + offset : nullptr;
        };
        // Reads a NUL-terminated string inside [begin, begin + size) of the file.
        auto string = [&](uint64_t begin, uint64_t size, uint64_t index, std::string& out) -> bool
        {
            if (index >= size || !read(begin, size))
                return false;
            auto const* text = reinterpret_cast<char const*>(file.data() + begin + index);
            std::size_t const limit = std::size_t(size - index);
            std::size_t const length = strnlen(text, limit);
            if (length == limit)
                return false;
            out.assign(text, length);
            return true;
        };

        auto ehdr = reinterpret_cast<Elf64_Ehdr const*>(read(0, sizeof(Elf64_Ehdr)));
        if (!ehdr || std::memcmp(ehdr->e_ident, ELFMAG, SELFMAG) != 0)
            return fail("not an ELF file");
        if (ehdr->e_ident[EI_CLASS] != ELFCLASS64 || ehdr->e_ident[EI_DATA] != ELFDATA2LSB || ehdr->e_machine != EM_X86_64)
            return fail("not an x86_64 ELF64 image");
        if (ehdr->e_type != ET_DYN)
            return fail("not a shared object");
        if (ehdr->e_shentsize != sizeof(Elf64_Shdr) || ehdr->e_phentsize != sizeof(Elf64_Phdr))
            return fail("unexpected ELF header entry sizes");

        auto phdrs = reinterpret_cast<Elf64_Phdr const*>(read(ehdr->e_phoff, uint64_t(ehdr->e_phnum) * sizeof(Elf64_Phdr)));
        if (!phdrs)
            return fail("truncated program header table");
        for (uint16_t i = 0; i < ehdr->e_phnum; ++i)
            if (phdrs[i].p_type == PT_GNU_STACK && (phdrs[i].p_flags & PF_X))
                return fail("requests an executable stack");

        auto shdrs = reinterpret_cast<Elf64_Shdr const*>(read(ehdr->e_shoff, uint64_t(ehdr->e_shnum) * sizeof(Elf64_Shdr)));
        if (!shdrs || !ehdr->e_shnum || ehdr->e_shstrndx >= ehdr->e_shnum)
            return fail("truncated section table");
        Elf64_Shdr const& names = shdrs[ehdr->e_shstrndx];

        Elf64_Shdr const* dynamic = nullptr;
        Elf64_Shdr const* dynsym = nullptr;
        for (uint16_t i = 0; i < ehdr->e_shnum; ++i)
        {
            std::string name;
            if (!string(names.sh_offset, names.sh_size, shdrs[i].sh_name, name))
                return fail("bad section name");
            if (name == sectionName && shdrs[i].sh_type != SHT_NOBITS)
            {
                auto data = read(shdrs[i].sh_offset, shdrs[i].sh_size);
                if (!data)
                    return fail("truncated plugin section");
                info.section.assign(reinterpret_cast<char const*>(data), std::size_t(shdrs[i].sh_size));
                info.section.resize(strnlen(info.section.c_str(), info.section.size()));
            }
            if (shdrs[i].sh_type == SHT_DYNAMIC)
                dynamic = &shdrs[i];
            if (shdrs[i].sh_type == SHT_DYNSYM)
                dynsym = &shdrs[i];
        }

        if (!dynamic || !dynsym)
            return fail("no dynamic section or dynamic symbol table");

        auto linked = [&](Elf64_Shdr const& s) -> Elf64_Shdr const* { return s.sh_link < ehdr->e_shnum ? &shdrs[s.sh_link] : nullptr; };

        Elf64_Shdr const* dynstr = linked(*dynamic);
        if (!dynstr || dynamic->sh_entsize != sizeof(Elf64_Dyn))
            return fail("bad dynamic section");
        auto dyn = reinterpret_cast<Elf64_Dyn const*>(read(dynamic->sh_offset, dynamic->sh_size));
        if (!dyn)
            return fail("truncated dynamic section");
        for (uint64_t i = 0, n = dynamic->sh_size / sizeof(Elf64_Dyn); i < n && dyn[i].d_tag != DT_NULL; ++i)
        {
            switch (dyn[i].d_tag)
            {
                case DT_NEEDED:
                {
                    std::string soname;
                    if (!string(dynstr->sh_offset, dynstr->sh_size, dyn[i].d_un.d_val, soname))
                        return fail("bad DT_NEEDED entry");
                    info.needed.push_back(std::move(soname));
                    break;
                }
                // A plugin must find its libraries where the host does, never next to itself.
                case DT_RPATH:
                case DT_RUNPATH:
                    return fail("carries an RPATH/RUNPATH");
                case DT_TEXTREL:
                    return fail("has text relocations (not built with -fPIC)");
                case DT_FLAGS:
                    if (dyn[i].d_un.d_val & DF_TEXTREL)
                        return fail("has text relocations (not built with -fPIC)");
                    break;
                default:
                    break;
            }
        }

        Elf64_Shdr const* symstr = linked(*dynsym);
        if (!symstr || dynsym->sh_entsize != sizeof(Elf64_Sym))
            return fail("bad dynamic symbol table");
        auto syms = reinterpret_cast<Elf64_Sym const*>(read(dynsym->sh_offset, dynsym->sh_size));
        if (!syms)
            return fail("truncated dynamic symbol table");
        for (uint64_t i = 1, n = dynsym->sh_size / sizeof(Elf64_Sym); i < n; ++i)
        {
            if (syms[i].st_shndx != SHN_UNDEF || ELF64_ST_BIND(syms[i].st_info) != STB_GLOBAL)
                continue;
            std::string name;
            if (!string(symstr->sh_offset, symstr->sh_size, syms[i].st_name, name))
                return fail("bad dynamic symbol name");
            if (!name.empty())
                info.hostSymbols.push_back(std::move(name));
        }
        std::sort(info.hostSymbols.begin(), info.hostSymbols.end());
        info.hostSymbols.erase(std::unique(info.hostSymbols.begin(), info.hostSymbols.end()), info.hostSymbols.end());

        info.ok = true;
        return info;
    }

    /// Libraries a plugin may need besides the process itself: the C and C++ runtimes the host
    /// already loads. Boost, fmt, OpenSSL, MySQL come from the host (statically linked, exported),
    /// never from a second copy.
    inline bool IsAllowedNeeded(std::string const& soname)
    {
        static char const* const allowed[] = {
            "libstdc++.so.6", "libm.so.6", "libgcc_s.so.1", "libc.so.6", "ld-linux-x86-64.so.2",
            "libpthread.so.0", "libdl.so.2", "librt.so.1",
            // The OpenSSL worldserver itself runs with.
            "libssl.so.3", "libcrypto.so.3" };
        return std::any_of(std::begin(allowed), std::end(allowed), [&](char const* a) { return soname == a; });
    }
}

#endif // _COA_PLUGIN_ELF_H_
