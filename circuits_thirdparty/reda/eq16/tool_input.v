module eq16(input a0, input a1, input a2, input a3, input a4, input a5, input a6, input a7, input a8, input a9, input a10, input a11, input a12, input a13, input a14, input a15, input b0, input b1, input b2, input b3, input b4, input b5, input b6, input b7, input b8, input b9, input b10, input b11, input b12, input b13, input b14, input b15, output eq);
  assign eq = ({a15, a14, a13, a12, a11, a10, a9, a8, a7, a6, a5, a4, a3, a2, a1, a0} == {b15, b14, b13, b12, b11, b10, b9, b8, b7, b6, b5, b4, b3, b2, b1, b0});
endmodule
