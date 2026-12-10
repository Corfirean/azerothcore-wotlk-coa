#
# This file is part of the AzerothCore Project. See AUTHORS file for Copyright information
#
# This file is free software; as a special exception the author gives
# unlimited permission to copy and/or distribute it, with or without
# modifications, as long as this notice is preserved.
#
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY, to the extent permitted by law; without even the
# implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
#

CU_RUN_HOOK(BEFORE_GAME_LIBRARY)

CollectSourceFiles(
  ${CMAKE_CURRENT_SOURCE_DIR}
  PRIVATE_SOURCES
  # Exclude
  ${CMAKE_CURRENT_SOURCE_DIR}/PrecompiledHeaders)

if (USE_COREPCH)
  set(PRIVATE_PCH_HEADER PrecompiledHeaders/gamePCH.h)
endif ()

# Group sources
GroupSources(${CMAKE_CURRENT_SOURCE_DIR})

add_library(game-interface INTERFACE)

CollectIncludeDirectories(
  ${CMAKE_CURRENT_SOURCE_DIR}
  PUBLIC_INCLUDES
  # Exclude
  ${CMAKE_CURRENT_SOURCE_DIR}/PrecompiledHeaders)

target_include_directories(game-interface
  INTERFACE
    ${PUBLIC_INCLUDES})

target_link_libraries(game-interface
  INTERFACE
    shared)

if (MSVC)
  set(GAME_COMPILE_SOURCES ${PRIVATE_SOURCES})
  list(FILTER GAME_COMPILE_SOURCES INCLUDE REGEX "\\.(c|cc|cpp)$")
  list(SORT GAME_COMPILE_SOURCES)
  set(GAME_HEADER_SOURCES ${PRIVATE_SOURCES})
  list(FILTER GAME_HEADER_SOURCES EXCLUDE REGEX "\\.(c|cc|cpp)$")
  list(LENGTH GAME_COMPILE_SOURCES GAME_SOURCE_COUNT)
  set(GAME_MAIN_SOURCES "")
  if (GAME_SOURCE_COUNT GREATER 0)
    list(SUBLIST GAME_COMPILE_SOURCES 0 48 GAME_MAIN_SOURCES)
  endif ()
  add_library(game STATIC ${GAME_MAIN_SOURCES} ${GAME_HEADER_SOURCES})
  set(GAME_ALL_LIB_TARGETS game)
  set(GAME_PARTITION_OFFSET 48)
  set(GAME_PARTITION_INDEX 1)
  while (GAME_PARTITION_OFFSET LESS GAME_SOURCE_COUNT)
    list(SUBLIST GAME_COMPILE_SOURCES ${GAME_PARTITION_OFFSET} 48 GAME_PARTITION_SOURCES)
    set(GAME_PARTITION_TARGET game-part-${GAME_PARTITION_INDEX})
    add_library(${GAME_PARTITION_TARGET} STATIC ${GAME_PARTITION_SOURCES})
    add_dependencies(${GAME_PARTITION_TARGET} revision.h)
    target_include_directories(${GAME_PARTITION_TARGET} PRIVATE ${CMAKE_CURRENT_BINARY_DIR})
    target_link_libraries(${GAME_PARTITION_TARGET} PRIVATE acore-core-interface PUBLIC game-interface libsidecar)
    set_target_properties(${GAME_PARTITION_TARGET} PROPERTIES FOLDER "server")
    target_link_libraries(game PUBLIC ${GAME_PARTITION_TARGET})
    list(APPEND GAME_ALL_LIB_TARGETS ${GAME_PARTITION_TARGET})
    math(EXPR GAME_PARTITION_OFFSET "${GAME_PARTITION_OFFSET} + 48")
    math(EXPR GAME_PARTITION_INDEX "${GAME_PARTITION_INDEX} + 1")
  endwhile ()
else ()
  add_library(game STATIC ${PRIVATE_SOURCES})
  set(GAME_ALL_LIB_TARGETS game)
endif ()
set_property(GLOBAL PROPERTY GAME_ALL_LIB_TARGETS ${GAME_ALL_LIB_TARGETS})

add_dependencies(game revision.h)

target_include_directories(game
  PRIVATE
    ${CMAKE_CURRENT_BINARY_DIR})

target_link_libraries(game
  PRIVATE
    acore-core-interface
  PUBLIC
    game-interface
    libsidecar)

set_target_properties(game
  PROPERTIES
    FOLDER
      "server")

if (WITH_GAME_UNITY_BUILD)
  set_source_files_properties(
    ${CMAKE_CURRENT_SOURCE_DIR}/AI/ScriptedAI/ScriptedFollowerAI.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/AI/SmartScripts/SmartScript.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/Movement/Spline/MovementPacketBuilder.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/Spells/SpellInfo.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/Spells/SpellMgr.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/Warden/WardenMac.cpp
    PROPERTIES SKIP_UNITY_BUILD_INCLUSION ON)
  set_target_properties(${GAME_ALL_LIB_TARGETS} PROPERTIES UNITY_BUILD ON UNITY_BUILD_BATCH_SIZE 8)
endif()

# Generate precompiled header
if (USE_COREPCH)
  add_cxx_pch("${GAME_ALL_LIB_TARGETS}" ${PRIVATE_PCH_HEADER})
endif ()

CU_RUN_HOOK(AFTER_GAME_LIBRARY)
