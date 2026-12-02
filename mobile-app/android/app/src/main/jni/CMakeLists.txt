cmake_minimum_required(VERSION 3.22)
project(appmodules)

include(${REACT_ANDROID_DIR}/cmake-utils/ReactNative-application.cmake)
add_subdirectory(../../../../whisper ${CMAKE_CURRENT_BINARY_DIR}/oraya-whisper)
