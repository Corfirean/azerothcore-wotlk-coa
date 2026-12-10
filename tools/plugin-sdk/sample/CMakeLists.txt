# Smallest real plugin: built in CI against a freshly exported SDK and loaded with
# worldserver --plugins-check, to prove the host + SDK pair works before modules are built.
#   cmake -S . -B b -G Ninja -DCMAKE_PREFIX_PATH=<sdk>/cmake && cmake --build b
cmake_minimum_required(VERSION 3.24)
project(coa_sdk_sample CXX)
find_package(CoAPluginSDK REQUIRED CONFIG)
coa_add_plugin(sdk-sample plugin.cpp)
